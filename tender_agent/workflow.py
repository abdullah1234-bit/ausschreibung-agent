"""The steps of one run, connected with LangGraph. Three of them wait for a person.

    match ─► pick ─► documents ─► read ─► decide ─► end
             waits   waits         ▲       waits
                       ▲───────────┴─ nothing to read, or "again"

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
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import documents, match, requirements, store
from .profile import Profile

DECISION = re.compile(r"(no[- ]?go|go|again)(?:[\s,:]+(.*))?", re.IGNORECASE | re.DOTALL)


class State(TypedDict, total=False):
    limit: int  # how many matches to show
    matches: list[dict]  # id, title, score, words
    tender: dict  # the picked one: id, title, and which version of the notice you saw
    folder: str
    findings: list[dict]
    not_read: list[str]
    problem: str | None  # why the last answer did not work
    outcome: str  # "go", "no-go", or "none" if no tender was picked
    note: str  # your reason


def build(profile: Profile, model, db_path: Path, saver, clock: Callable[[], datetime] | None = None):
    clock = clock or (lambda: datetime.now(timezone.utc))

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

    def read(state: State) -> Command[Literal["documents", "decide"]]:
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
        return Command(update={"findings": findings, "not_read": found.not_read, "problem": None}, goto="decide")

    def decide(state: State) -> Command[Literal["documents", "decide", "__end__"]]:
        answer = DECISION.fullmatch(interrupt({"ask": "decide", "problem": state.get("problem")}).strip())
        if not answer:
            return Command(update={"problem": "Please type go, no-go or again."}, goto="decide")
        choice, note = answer[1].casefold(), (answer[2] or "").strip()
        if choice == "again":
            return Command(update={"problem": None}, goto="documents")
        outcome = "go" if choice == "go" else "no-go"
        return Command(update={"outcome": outcome, "note": note, "problem": None}, goto=END)

    graph = StateGraph(State)
    graph.add_node("match", match_tenders)
    graph.add_node("pick", pick)
    graph.add_node("documents", ask_for_documents)
    graph.add_node("read", read)
    graph.add_node("decide", decide)
    graph.add_edge(START, "match")
    return graph.compile(checkpointer=saver)
