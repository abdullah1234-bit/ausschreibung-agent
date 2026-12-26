"""The steps of one run, connected with LangGraph. Four of them wait for a person.

    match ─► pick ─► documents ─► read ─► advise ─► decide ─► write ─► check ─► approve ─► save ─► end
             waits   waits                          waits      ▲      ▲  │      waits
                       ▲────── nothing to read, or "again" ┘   │      └ fix     │
                                                               └─── "change" ───┘

- check looks at every sentence of the draft. Refused ones go to fix once, then back to check.

- A node is one step: a function that gets the state and returns what changed.
- The state is the memory of a run. Only simple values, so it can be saved in a file.
- After every step LangGraph saves the state (a "checkpoint"). So you can close the program
  and continue the same run days later.
- interrupt() stops a run and waits for an answer. When the answer comes, that node starts
  again FROM ITS FIRST LINE. So a node that waits does nothing else: the slow work with AI
  calls is in a node of its own.
"""

import re
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import advice, claims, documents, draft, match, requirements, store
from .config import BIDS_DIR
from .draft import Sentence
from .models import Tender
from .profile import Profile
from .requirements import Finding
from .tracing import traced

DECISION = re.compile(r"(no[- ]?go|go|again)(?:[\s,:]+(.*))?", re.IGNORECASE | re.DOTALL)
APPROVAL = re.compile(r"(approve|drop|change)(?:[\s,:]+(.*))?", re.IGNORECASE | re.DOTALL)


class State(TypedDict, total=False):
    limit: int  # how many matches to show
    trace: str  # the id under which Langfuse collects the AI calls of this run
    matches: list[dict]  # id, title, score, words
    tender: dict  # the picked one: id, title, and which version of the notice you saw
    folder: str
    findings: list[dict]
    not_read: list[str]
    problem: str | None  # why the last answer did not work
    outcome: str  # "go", "no-go", or "none" if no tender was picked
    note: str  # your reason
    advice: dict
    sentences: list[dict]  # the bid draft, with the verdict of the checker
    wish: str  # what you want to change in the draft
    fixed: bool  # refused sentences get only one more chance
    changed: str | None  # why you see the draft again
    approved: bool
    files: list[str]


def load_findings(state: State) -> list[Finding]:
    return [Finding(**f) for f in state["findings"]]


def load_sentences(state: State) -> list[Sentence]:
    return [Sentence(**s) for s in state["sentences"]]


def build(profile: Profile, model, db_path: Path, saver, clock: Callable[[], datetime] | None = None, bids: Path = BIDS_DIR):
    clock = clock or (lambda: datetime.now(timezone.utc))

    def published(state: State) -> Tender | None:
        with closing(store.connect(db_path)) as db:
            return store.get(db, state["tender"]["id"])

    def sources(state: State) -> dict[str, str]:
        tender = published(state)
        text = draft.about(state["tender"]["title"], tender and tender.description, tender and tender.buyer)
        return draft.sources(profile.company.facts, load_findings(state), text)

    def match_tenders(state: State) -> Command[Literal["pick", "__end__"]]:
        now = clock()
        with closing(store.connect(db_path)) as db:
            ranked, _ = match.rank(store.open_tenders(db, now), profile, now)
        matches = [
            {"id": m.tender.procedure_id, "title": m.tender.title, "score": m.score, "words": m.words}
            for m in ranked[: state["limit"]]
        ]
        if not matches:
            return Command(update={"matches": [], "outcome": "none"}, goto=END)
        return Command(update={"matches": matches}, goto="pick")

    def pick(state: State) -> Command[Literal["pick", "documents", "__end__"]]:
        answer = interrupt({"ask": "pick", "problem": state.get("problem")}).strip().casefold()
        if answer == "none":
            return Command(update={"outcome": "none", "problem": None}, goto=END)
        count = len(state["matches"])
        if not (answer.isdecimal() and 1 <= int(answer) <= count):
            return Command(update={"problem": f"Please type a number from 1 to {count}, or none."}, goto="pick")
        chosen = state["matches"][int(answer) - 1]
        with closing(store.connect(db_path)) as db:
            tender = store.get(db, chosen["id"])
        picked = {
            "id": chosen["id"], "title": chosen["title"],
            "notice_id": tender and tender.notice_id, "version": tender and tender.version,
            "deadline": tender and tender.last_deadline,
        }
        return Command(update={"tender": picked, "problem": None}, goto="documents")

    def ask_for_documents(state: State) -> Command[Literal["documents", "read"]]:
        answer = interrupt({"ask": "documents", "problem": state.get("problem")}).strip().strip("\"'")
        if not answer or not Path(answer).expanduser().exists():
            return Command(update={"problem": f"There is no folder named {answer}"}, goto="documents")
        # The full path, so it still works if you continue from another folder.
        return Command(update={"folder": str(Path(answer).expanduser().resolve()), "problem": None}, goto="read")

    @traced
    def read(state: State) -> Command[Literal["documents", "advise"]]:
        """If the AI fails here, the run stays at this step. Next time it tries again,
        and parts that were already read come from the cache."""
        try:
            found = documents.read(state["folder"])
        except FileNotFoundError as error:
            return Command(update={"problem": str(error)}, goto="documents")
        if not found.pages:
            problem = "\n- ".join([f"No readable PDF text in {state['folder']}", *found.not_read])
            return Command(update={"problem": problem}, goto="documents")
        findings = [asdict(f) for f in requirements.find(found.pages, model)]
        return Command(update={"findings": findings, "not_read": found.not_read, "problem": None}, goto="advise")

    @traced
    def advise(state: State) -> dict:
        tender = published(state)
        # Lots can have different deadlines. Then we can't say which one counts.
        notice = tender.last_deadline if tender and tender.first_deadline == tender.last_deadline else None
        result = advice.advise(load_findings(state), state["not_read"], profile, model, clock(), notice)
        return {"advice": advice.save(result)}

    def decide(state: State) -> Command[Literal["documents", "decide", "write", "__end__"]]:
        answer = DECISION.fullmatch(interrupt({"ask": "decide", "problem": state.get("problem")}).strip())
        if not answer:
            return Command(update={"problem": "Please type go, no-go or again."}, goto="decide")
        choice, note = answer[1].casefold(), (answer[2] or "").strip()
        if choice == "again":
            return Command(update={"problem": None}, goto="documents")
        outcome = "go" if choice == "go" else "no-go"
        return Command(
            update={"outcome": outcome, "note": note, "problem": None}, goto="write" if outcome == "go" else END
        )

    @traced
    def write(state: State) -> dict:
        before = load_sentences(state) if state.get("wish") else None
        given = advice.load(state["advice"]) if state.get("advice") else None
        sentences = draft.write(sources(state), model, given, state.get("wish", ""), before)
        return {"sentences": [asdict(s) for s in sentences], "fixed": False}

    @traced
    def check(state: State) -> Command[Literal["fix", "approve"]]:
        sentences = claims.check(load_sentences(state), sources(state), profile.name, model)
        again = not state["fixed"] and any(s.status == "refused" for s in sentences)
        return Command(update={"sentences": [asdict(s) for s in sentences]}, goto="fix" if again else "approve")

    @traced
    def fix(state: State) -> dict:
        sentences = draft.fix(load_sentences(state), sources(state), model)
        return {"sentences": [asdict(s) for s in sentences], "fixed": True}

    def approve(state: State) -> Command[Literal["approve", "check", "write", "save", "__end__"]]:
        answer = APPROVAL.fullmatch(interrupt({"ask": "approve", "problem": state.get("problem"), "changed": state.get("changed")}).strip())
        choice, wish = (answer[1].casefold(), (answer[2] or "").strip()) if answer else ("", "")
        sentences = load_sentences(state)
        if choice == "drop":
            return Command(update={"approved": False, "problem": None}, goto=END)
        if choice == "change" and wish:
            return Command(update={"wish": wish, "problem": None, "changed": None}, goto="write")
        if choice != "approve" or wish:  # "approve, but ..." is not an approval
            return Command(update={"problem": "Please type approve, change and what to change, or drop.", "changed": None}, goto="approve")
        if not any(s.passed for s in sentences):
            return Command(update={"problem": "No sentence passed the check, so there is nothing to approve."}, goto="approve")
        # You may have edited profile.toml since the check. Then the old proof is worth nothing.
        known = sources(state)
        stale = [s for s in sentences if s.passed and any(known.get(name) != text for name, text in s.evidence.items())]
        if stale:
            fresh = [replace(s, status="new", why="", evidence={}) if s in stale else s for s in sentences]
            changed = f"The facts behind {len(stale)} sentences changed, so they were checked again. Please look at the draft again."
            return Command(update={"sentences": [asdict(s) for s in fresh], "problem": None, "changed": changed}, goto="check")
        return Command(update={"approved": True, "problem": None}, goto="save")

    def save(state: State, config: RunnableConfig) -> dict:
        """Two files on your computer. Nothing is sent to anyone."""
        folder = bids / f"run-{config['configurable']['thread_id']}"
        folder.mkdir(parents=True, exist_ok=True)
        tender, findings, sentences = published(state), load_findings(state), load_sentences(state)
        given = advice.load(state["advice"]) if state.get("advice") else None
        texts = {
            "angebot-entwurf.md": draft.bid_text(state["tender"]["title"], tender and tender.buyer, profile.name, sentences, findings),
            "check-report.txt": draft.check_report(sentences, findings, given),
        }
        for name, text in texts.items():
            (folder / name).write_text(text, encoding="utf-8")
        return {"files": [str(folder / name) for name in texts]}

    graph = StateGraph(State)
    graph.add_node("match", match_tenders)
    graph.add_node("pick", pick)
    graph.add_node("documents", ask_for_documents)
    graph.add_node("read", read)
    graph.add_node("advise", advise)
    graph.add_node("decide", decide)
    graph.add_node("write", write)
    graph.add_node("check", check)
    graph.add_node("fix", fix)
    graph.add_node("approve", approve)
    graph.add_node("save", save)
    graph.add_edge(START, "match")
    graph.add_edge("advise", "decide")
    graph.add_edge("write", "check")
    graph.add_edge("fix", "check")
    graph.add_edge("save", END)
    return graph.compile(checkpointer=saver)
