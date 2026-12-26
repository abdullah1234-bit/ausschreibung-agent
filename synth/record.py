"""Saves the AI answers for the demo page. Needs the Gemini key, about 30 to 35 calls.

python -m synth.record              # work through all four tenders with the real AI and save its answers
python -m synth.record --continue   # keep the saved answers and ask only for the missing ones
python -m synth.record --print      # also print them as text, to copy them out of a GitHub Actions log

Do this again after you change the instructions, the invented documents, the profile or the PDF reader.
A test fails when the saved answers no longer fit.
"""

import argparse
import base64
import io
import sys
import tarfile
import tempfile
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from tender_agent import advice, draft, workflow
from tender_agent.model import Gemini, ModelError

from . import demo


def walk(model, name: str, folder: Path) -> dict:
    """One whole run: pick the tender, read, advice, always go, draft, approve. Returns the last state."""
    graph = demo.build(model, folder, InMemorySaver())
    here = {"configurable": {"thread_id": name}}
    state = graph.invoke({"limit": 10}, here)
    number = [m["id"] for m in state["matches"]].index(name) + 1
    for answer in (str(number), str(demo.documents(name)), "go", "approve"):
        state = graph.invoke(Command(resume=answer), here)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save the AI answers for the demo.")
    parser.add_argument("--continue", dest="keep", action="store_true", help="ask only for missing answers")
    parser.add_argument("--print", dest="show", action="store_true", help="print the saved answers as text")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if not args.keep:
        for old in demo.ANSWERS.glob("*.json"):
            old.unlink()
    model = Gemini(demo.MODEL, demo.ANSWERS)
    code = 0
    for name in demo.NOTICES:
        with tempfile.TemporaryDirectory() as folder:
            try:
                state = walk(model, name, Path(folder))
            except ModelError as error:
                print(f"{name}: {error}", file=sys.stderr)
                code = 1
                break
        findings, sentences = workflow.load_findings(state), workflow.load_sentences(state)
        print(f"\n===== {name} | approved: {state.get('approved')} | calls so far: {model.calls}\n")
        print(advice.report(advice.load(state["advice"]), findings, {}))
        print(draft.check_report(sentences, findings, None))
    if args.show:
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:xz") as tar:
            for path in sorted(demo.ANSWERS.glob("*.json")):
                tar.add(path, path.name)
        text = base64.b64encode(packed.getvalue()).decode()
        print("\n".join(f"ANSWERS {text[i:i + 4000]}" for i in range(0, len(text), 4000)))
    return code


if __name__ == "__main__":
    sys.exit(main())
