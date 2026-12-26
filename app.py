"""The demo page. It runs the real workflow, but the answers of the AI were saved before (see synth/demo.py).

streamlit run app.py

No key, no calls to an AI, nothing is sent. Every visitor gets an own run, in memory only.
"""

import re
import tempfile
from pathlib import Path

import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from synth import demo
from tender_agent import advice, draft, read, workflow
from tender_agent import profile as profiles
from tender_agent.config import PROFILE_PATH
from tender_agent.model import ModelError
from tender_agent.show import german_time

HERE = {"configurable": {"thread_id": "demo"}}
REPO = "https://github.com/abdullah1234-bit/ausschreibung-agent"
STEPS = {"pick": "Pick a tender", "documents": "Hand over documents", "decide": "Go or no-go", "approve": "Check the bid"}
DOING = {
    "match": "Compared the tenders with the company profile (plain code)",
    "read": "Read the PDFs and checked that every quote is really on its page",
    "advise": "Compared the requirements with the company",
    "write": "Wrote the bid draft in German",
    "check": "Checked every sentence of the draft",
    "fix": "Tried once to correct the refused sentences",
    "save": "Saved the draft and the check report",
}
VERDICT = {
    "go": (st.success, "Go", "Nothing speaks against a bid."),
    "clarify": (st.warning, "Clarify first", "No knock-out found, but some points are open."),
    "no-go": (st.error, "No-go", "At least one condition is not fulfilled."),
}
SCORES = [
    ("Facts found in the documents, such as deadlines and requirements", "54 of 55"),
    ("Tenders with the right advice", "4 of 4"),
    ("Reasons for a no-go that were found", "20 of 20"),
    ("Wrong sentences that got past the checker", "0 of 49"),
    ("Right sentences that were refused too", "7 of 31"),
]


@st.cache_resource
def company() -> profiles.Profile:
    return profiles.load(PROFILE_PATH)


def advance(step) -> None:
    """Run until the next question. Remember the steps, so the page can show them."""
    done = []
    try:
        for event in st.session_state.graph.stream(step, HERE, stream_mode="tasks"):
            if "input" in event and event["name"] in DOING:
                done.append(DOING[event["name"]])
    except ModelError as error:
        st.session_state.error = str(error)
    st.session_state.done = done


def start() -> None:
    st.session_state.folder = tempfile.TemporaryDirectory()  # deleted when the visit ends
    st.session_state.graph = demo.build(demo.Replay(), Path(st.session_state.folder.name), InMemorySaver())
    st.session_state.error = None
    advance({"limit": 10})


def answer(text: str) -> None:
    advance(Command(resume=text))


def show_pick(state: dict) -> None:
    st.subheader("Which tender do you want to look at?")
    st.write("Sorted by how many words in the notice fit the company. No AI is needed for this. A good place does not mean a good chance: that comes later.")
    tenders = {t.procedure_id: t for t in demo.tenders(demo.TODAY)}
    for place, match in enumerate(state["matches"], 1):
        tender = tenders[match["id"]]
        words = [word for found in match["words"].values() for word in found]
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(f"**{place}. {tender.title}**  \n{tender.buyer} · Deadline {german_time(tender.first_deadline)}")
            left.caption(f"{match['score']:g} points for: {', '.join(words)}")
            right.button("Pick", key=f"pick-{tender.procedure_id}", on_click=answer, args=(str(place),), width="stretch")


def show_documents(state: dict) -> None:
    st.subheader("Here are the documents of this tender")
    st.write("With a real tender, you download these files yourself from the website of the buyer. Open one to see what the agent has to read.")
    folder = demo.documents(state["tender"]["id"])
    for path in sorted(folder.glob("*.pdf")):
        st.download_button(path.name, path.read_bytes(), path.name, "application/pdf", icon=":material/description:")
    st.button("Read the documents", type="primary", on_click=answer, args=(str(folder),))


def show_points(points: list, findings: list, facts: dict) -> None:
    for point in points:
        st.markdown(f"**{point.text}**  \n{point.why}" + (" *(AI)*" if point.by == "AI" else " *(plain code)*"))
        if point.finding is not None:
            found = findings[point.finding]
            st.caption(f"Tender: „{found.quote}“ ({found.file}, page {found.page})")
        for name in point.facts:
            st.caption(f"Company: {facts.get(name, name)}")


def show_decide(state: dict) -> None:
    given, findings, facts = advice.load(state["advice"]), workflow.load_findings(state), company().company.facts
    box, title, meaning = VERDICT[given.verdict]
    st.subheader("Do you want to bid?")
    box(f"**The agent says: {title}.** {meaning}")
    st.write("**The decision is yours.** The agent only gives advice.")
    left, right = st.columns(2)
    left.button("Go, write the bid", type="primary", on_click=answer, args=("go",), width="stretch")
    right.button("No-go, stop here", on_click=answer, args=("no-go",), width="stretch")
    if given.verdict == "no-go":
        st.caption("You can still press Go here, to see what the agent does then.")
    st.markdown("##### Why")
    for title, belongs in advice.GROUPS:
        if group := [p for p in given.points if belongs(p)]:
            important = title.startswith(("KNOCK", "UNCLEAR")) or (given.verdict == "go" and title == "FULFILLED")
            with st.expander(f"{title.capitalize()} ({len(group)})", expanded=important):
                show_points(group, findings, facts)
    if given.not_checked:
        st.write(f"The other {len(given.not_checked)} requirements were not compared, because the answer is already no.")
    for side in ("for", "against"):
        if hints := [h["text"] for h in given.hints if h["side"] == side]:
            with st.expander(f"More reasons {side} a bid, from the AI ({len(hints)})"):
                st.markdown("\n".join(f"- {text}" for text in hints))
    with st.expander(f"Everything found in the documents ({len(findings)})"):
        rows = [
            {"What": f.summary, "Kind": f.kind, "Date": read.german_date(f.date) if f.date else "", "File": f.file, "Page": f.page,
             "Exact words": f.quote, "Check": f.problem or "quote is on the page"} for f in findings
        ]
        st.dataframe(rows, hide_index=True)


def show_draft(state: dict) -> None:
    sentences, findings = workflow.load_sentences(state), workflow.load_findings(state)
    buyer = demo.NOTICES[state["tender"]["id"]][2]
    bid, checks = st.tabs(["The bid draft", "Proof for every sentence"])
    with bid, st.container(border=True):
        text = draft.bid_text(state["tender"]["title"], buyer, company().name, sentences, findings)
        st.markdown(re.sub(r"^#", "####", text, flags=re.M))  # smaller headings than the page itself
    with checks:
        for title, status in (("Promises. Check that you can keep them", "promise"), ("Taken out, because it was not proven", "refused"),
                              ("Proven", "proven")):
            if group := [s for s in sentences if s.status == status]:
                st.markdown(f"##### {title} ({len(group)})")
                for sentence in group:
                    with st.expander(sentence.text):
                        for name, text in sentence.evidence.items():
                            who = "Notice" if name == "T" else "Tender" if text not in company().company.facts.values() else "Company"
                            st.caption(f"{who}: {text}")
                        if sentence.why:
                            st.write(f"Why: {sentence.why}")


def show_approve(state: dict) -> None:
    st.subheader("Is this bid draft good?")
    refused = sum(s["status"] == "refused" for s in state["sentences"])
    st.write(f"A second AI role and plain code checked every sentence. {refused or 'No'} sentence{'s' * (refused != 1)} had no full proof and "
             f"{'was' if refused == 1 else 'were'} taken out.")
    if state["advice"]["verdict"] == "no-go":
        st.warning("The advice was no-go. The draft does not solve that: the buyer would most likely exclude this bid.")
    left, right = st.columns(2)
    left.button("Approve", type="primary", on_click=answer, args=("approve",), width="stretch")
    right.button("Drop it", on_click=answer, args=("drop",), width="stretch")
    st.caption("In the full version you can also type what should change. That needs new AI answers, so it does not work in this demo. "
               "The text is shown exactly as the AI wrote it, with its mistakes. The checker finds false claims, not clumsy sentences.")
    show_draft(state)


def show_end(state: dict) -> None:
    if state["outcome"] == "no-go":
        st.subheader("Finished: no bid")
        st.write("You decided against this tender. The agent stops here and writes nothing.")
    elif state.get("files"):
        st.subheader("Finished: the draft is ready")
        st.write("Prices, signature and attachments are up to you. The agent never sends anything to anyone.")
        for name in state["files"]:
            st.download_button(Path(name).name, Path(name).read_bytes(), Path(name).name, "text/plain", icon=":material/download:")
        show_draft(state)
    else:
        st.subheader("Finished: draft dropped")
        st.write("Nothing was saved.")


st.set_page_config("Ausschreibung-Agent", page_icon=":material/gavel:")
st.title("Ausschreibung-Agent")
st.write("An AI agent that helps a small German IT company decide which public tenders (Ausschreibungen) to bid on, and drafts the bid. "
         "A person makes every decision.")
st.info(f"**This is a replay.** The program really runs, but the AI answers were saved on {demo.TODAY:%d.%m.%Y}. "
        "All tenders, buyers and the company are invented.")

if "graph" not in st.session_state:
    start()

snapshot = st.session_state.graph.get_state(HERE)
now = snapshot.interrupts[0].value["ask"] if snapshot.interrupts else None
names = list(STEPS)
place = names.index(now) if now else len(names)
st.markdown(" → ".join(
    f"**:primary[{i + 1}. {STEPS[name]}]**" if i == place else f":gray[{'✓' if i < place else f'{i + 1}.'} {STEPS[name]}]"
    for i, name in enumerate(names)
))
if st.session_state.done:
    st.caption("The agent just did this: " + ". ".join(st.session_state.done) + ".")

if st.session_state.error:
    st.error(st.session_state.error)
elif now:
    {"pick": show_pick, "documents": show_documents, "decide": show_decide, "approve": show_approve}[now](snapshot.values)
else:
    show_end(snapshot.values)
if now != "pick":
    st.button("Start again with another tender", on_click=start, type="tertiary", icon=":material/restart_alt:")

st.divider()
with st.expander("How good is it? The test results"):
    st.table([{"What was tested": what, "Result": result} for what, result in SCORES])
    st.write("Please read these numbers with care. An AI (Claude) wrote the test cases, the right answers and the program. "
             "The agent was improved on these same cases, so real tenders will go worse.")
st.caption(f"Learning project, not legal advice. [Code and details on GitHub]({REPO})")
