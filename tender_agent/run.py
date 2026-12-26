"""Work on one tender, step by step. The agent stops and waits when a decision is yours.

python -m tender_agent.run             # continue your newest open run, or start the first one
python -m tender_agent.run --new       # start another run
python -m tender_agent.run --list      # all runs and what they wait for
python -m tender_agent.run --number 2  # continue run 2

Press Enter without an answer to stop. Everything is saved, so you can continue any time.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from . import advice, draft
from . import profile as profiles
from . import read, show, store, workflow
from .config import DB_PATH, PROFILE_PATH, RUNS_PATH
from .match import Match
from .match import describe as describe_match
from .model import Gemini, ModelError
from .models import Tender
from .profile import Profile

QUESTIONS = {
    "pick": "Which tender do you want to look at? Type its number, or none",
    "documents": "Where are the documents? Type the folder",
    "decide": "Your decision? Type go, no-go or again (= read the documents again). You can add a reason",
    "approve": "Your decision? Type approve (= save it as files), change and what to change, or drop",
}
WAITING = {
    "pick": "waits for you to pick a tender",
    "documents": "waits for the documents",
    "decide": "waits for your go or no-go",
    "approve": "waits for you to check the bid draft",
}
SLOW = {  # what to say before a step that takes a while
    "read": "Reading the documents ...", "advise": "Comparing with the company profile ...",
    "write": "Writing the bid draft ...", "check": "Checking every sentence ...", "fix": "Correcting refused sentences ...",
}


def config(number: int) -> dict:
    return {"configurable": {"thread_id": str(number)}}


def open_saver(path: Path) -> SqliteSaver:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Our state has only simple values. Refuse to load anything else from the file.
    return SqliteSaver(
        sqlite3.connect(path, check_same_thread=False), serde=JsonPlusSerializer(allowed_msgpack_modules=None)
    )


def numbers(saver: SqliteSaver) -> list[int]:
    return sorted({int(saved.config["configurable"]["thread_id"]) for saved in saver.list(None)})


def status(snapshot) -> str:
    state = snapshot.values
    title = state.get("tender", {}).get("title", "no tender yet")
    if not snapshot.next:
        note = f" ({state['note']})" if state.get("note") else ""
        if state["outcome"] == "none":
            return "finished: no tender picked"
        files = {True: ", bid draft saved", False: ", bid draft dropped"}.get(state.get("approved"), "")
        return f"finished: {state['outcome'].upper()}{note}{files} - {title}"
    if snapshot.interrupts:
        return f"{WAITING[snapshot.interrupts[0].value['ask']]} - {title}"
    return f"stopped in the middle of the step '{snapshot.next[0]}' - {title}"


def news(picked: dict, tender: Tender | None, now: datetime) -> list[str]:
    """A run can wait for days. What changed since you picked this tender?"""
    if tender is None:
        return ["This tender is no longer in the database."]
    found = []
    if tender.cancelled:
        found.append("The buyer cancelled this tender.")
    if (tender.notice_id, tender.version) != (picked["notice_id"], picked["version"]):
        found.append("The buyer published a correction after you picked it. Check if the documents changed too.")
        if tender.last_deadline != picked["deadline"]:
            before, after = show.german_time(picked["deadline"]), show.german_time(tender.last_deadline)
            found.append(f"The deadline changed from {before} to {after}.")
    if tender.last_deadline and datetime.fromisoformat(tender.last_deadline) < now:
        found.append("The deadline is over.")
    return found


def explain(ask: str, state: dict, db: sqlite3.Connection, now: datetime, profile: Profile) -> str:
    """Everything you need to see before you answer."""
    if ask == "pick":
        blocks = []
        for place, m in enumerate(state["matches"], 1):
            tender = store.get(db, m["id"])
            if tender:
                blocks.append(describe_match(place, Match(tender, m["score"], m["words"])))
            else:
                blocks.append(f"{place}. {m['title']}\n  No longer in the database.")
        return "\n\n".join(blocks)

    tender = store.get(db, state["tender"]["id"])
    blocks = [show.describe(tender) if tender else state["tender"]["title"]]
    changes = news(state["tender"], tender, now)
    if changes:
        blocks.append("\n".join(["WARNING:", *(f"- {change}" for change in changes)]))
    if ask == "documents":
        blocks.append(
            "Open the Documents link above, download the files and put them in one folder.\n"
            "That can take a while. You can stop now and continue when you have them."
        )
        return "\n\n".join(blocks)
    findings = workflow.load_findings(state)
    given = advice.load(state["advice"]) if state.get("advice") else None  # runs from before this step existed have none
    if ask == "decide":
        blocks.append(read.report(findings, state["not_read"]))
        if given:
            blocks.append(advice.report(given, findings, profile.company.facts))
    else:
        sentences = workflow.load_sentences(state)
        blocks.append(draft.bid_text(state["tender"]["title"], tender and tender.buyer, profile.name, sentences, findings))
        blocks.append(draft.check_report(sentences, findings, given))
    return "\n\n".join(blocks)


def ending(state: dict) -> str:
    if state["outcome"] == "none":
        if not state["matches"]:
            return "No open tender fits the profile. Load newer ones: python -m tender_agent.load"
        return "Finished. You picked no tender."
    text = f"Finished. Your decision: {state['outcome'].upper()} - {state['tender']['title']}"
    if state.get("files"):
        text += "\nThe draft and the check report are saved here:\n" + "\n".join(f"- {name}" for name in state["files"])
        text += "\nAdd prices, signature and attachments yourself. Nothing was sent to anyone."
    elif state["outcome"] == "go":
        text += "\nNo bid draft was saved."
    return text


def advance(graph, step, here: dict) -> None:
    """Run the next steps until the run ends or waits for the person."""
    # "sync" = save before the next step starts, so a crash loses nothing.
    for event in graph.stream(step, here, stream_mode="tasks", durability="sync"):
        if "input" in event and event["name"] in SLOW:  # a step starts (the end of a step has no input)
            print(SLOW[event["name"]], file=sys.stderr)


def command(args: argparse.Namespace, number: int) -> str:
    """What to type to continue, with the same files as now."""
    usual = {"profile": PROFILE_PATH, "db": DB_PATH, "runs": RUNS_PATH}
    files = "".join(f' --{name} "{getattr(args, name)}"' for name, path in usual.items() if getattr(args, name) != path)
    return f"python -m tender_agent.run --number {number}{files}"


def work(graph, number: int, limit: int, db_path: Path, profile: Profile, again: str) -> int:
    """Run until the end, or until the person stops answering."""
    here = config(number)
    snapshot = graph.get_state(here)
    if not snapshot.values:  # a new run
        advance(graph, {"limit": limit, "trace": uuid4().hex}, here)
    elif snapshot.next and not snapshot.interrupts:  # it stopped in the middle of a step
        advance(graph, None, here)

    first = True
    while (snapshot := graph.get_state(here)).next:
        question = snapshot.interrupts[0].value
        if first or not question["problem"]:
            with closing(store.connect(db_path)) as db:
                print(explain(question["ask"], snapshot.values, db, datetime.now(timezone.utc), profile), end="\n\n")
        if message := question["problem"] or question.get("changed"):
            print(message)
        first = False
        try:
            answer = input(f"{QUESTIONS[question['ask']]} (Enter = stop for now): ").strip()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if not answer:
            print(f"\nSaved. Run {number} {WAITING[question['ask']]}.")
            print(f"Continue any time: {again}")
            return 0
        print()
        advance(graph, Command(resume=answer), here)
    print(ending(snapshot.values))
    return 0


def main(argv: list[str] | None = None, model=None) -> int:
    parser = argparse.ArgumentParser(description="Work on a tender, with pauses for your decisions.")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--new", action="store_true", help="start a new run")
    which.add_argument("--list", action="store_true", help="show all runs")
    which.add_argument("--number", type=int, help="continue this run")
    parser.add_argument("--limit", type=int, default=10, help="how many matches a new run shows")
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--runs", type=Path, default=RUNS_PATH)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if not args.db.exists():
        print("No database yet. Run this first: python -m tender_agent.load", file=sys.stderr)
        return 1

    saver = open_saver(args.runs)
    with closing(saver.conn):
        profile = profiles.load(args.profile)
        graph = workflow.build(profile, model or Gemini(), args.db, saver, bids=args.runs.parent / "bids")
        known = numbers(saver)
        if args.list:
            for number in known:
                print(f"Run {number}: {status(graph.get_state(config(number)))}")
            if not known:
                print("No runs yet. Start one: python -m tender_agent.run")
            return 0
        if args.number is not None and args.number not in known:
            print(f"There is no run {args.number}. See all: python -m tender_agent.run --list", file=sys.stderr)
            return 1
        number = args.number
        if number is None and not args.new:
            number = next((n for n in reversed(known) if graph.get_state(config(n)).next), None)
        if number is None:
            number = max(known, default=0) + 1
        print(f"Run {number}\n")
        try:
            return work(graph, number, args.limit, args.db, profile, command(args, number))
        except ModelError as error:
            print(f"{error}\n\nYour answers are saved. Try this step again: {command(args, number)}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print(f"\nStopped. Continue any time: {command(args, number)}")
            return 0


if __name__ == "__main__":
    sys.exit(main())
