"""How well do we read tender documents? Compare with the answer key.

python -m tender_agent.evaluate_documents              # needs a Gemini key
python -m tender_agent.evaluate_documents --baseline   # word search only, no AI, no key

eval/documents has four invented tenders. We wrote them ourselves, so we know every right answer.

Score = facts we found, divided by all facts in the answer key. The goal is 90%.
A fact counts as found only if the quote is the right sentence on the right page.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from . import documents, requirements
from .config import DOCUMENTS_EVAL_DIR
from .documents import Page
from .model import Gemini, ModelError
from .requirements import Finding, plain

GOAL = 0.9
SAME = 0.6  # this share of the shorter text must be the same

_SIGNAL = re.compile(
    r"\b(muss|müssen|mindestens|mind\.|wenigstens|einzureichen|vorzulegen|beizufügen|nachzuweisen|erforderlich"
    r"|ausgeschlossen|spätestens|frist|bis zum|zertifikat|nachweis|erklärung)", re.I
)


def baseline(pages: list[Page]) -> list[Finding]:
    """No AI: every sentence with a typical word. Shows what the AI adds."""
    return [
        Finding("requirement", "other", "", page.file, page.number, sentence)
        for page in pages
        for sentence in re.split(r"(?<=[a-zäöüß)]\.)\s+", page.text)
        if _SIGNAL.search(sentence)
    ]


def same_text(a: str, b: str) -> float:
    a, b = plain(a), plain(b)
    if not a or not b:
        return 0
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match().size / min(len(a), len(b))


@dataclass
class Score:
    pairs: list[tuple[dict, Finding]]
    missed: list[dict]
    extra: list[Finding]  # not in the answer key: usually noise, sometimes a fair point
    unproven: list[Finding]

    @property
    def found(self) -> float:
        return len(self.pairs) / (len(self.pairs) + len(self.missed))

    @property
    def wrong_details(self) -> list[str]:
        """Found, but with the wrong kind, date, amount or must/optional."""
        return [
            f"{fact['id']}: {name} is {getattr(finding, name)}, should be {fact[name]}"
            for fact, finding in self.pairs
            for name in ("kind", "date", "amount", "must")
            if getattr(finding, name) != fact[name]
        ]


def score(key: list[dict], findings: list[Finding]) -> Score:
    """Pair facts and findings, the closest texts first. Each finding counts for one fact only."""
    proven = [f for f in findings if f.proven]
    options = []
    for i, fact in enumerate(key):
        for j, finding in enumerate(proven):
            likeness = max(
                (same_text(place["text"], finding.quote) for place in fact["places"]
                 if (place["file"], place["page"]) == (finding.file, finding.page)), default=0,
            )
            if likeness >= SAME:
                options.append((likeness, fact["kind"] == finding.kind, -i, -j))
    facts, used = {}, set()
    for _, _, i, j in sorted(options, reverse=True):
        if -i not in facts and -j not in used:
            facts[-i] = proven[-j]
            used.add(-j)
    return Score(
        pairs=[(key[i], finding) for i, finding in sorted(facts.items())],
        missed=[fact for i, fact in enumerate(key) if i not in facts],
        extra=[f for j, f in enumerate(proven) if j not in used],
        unproven=[f for f in findings if not f.proven],
    )


def main(argv: list[str] | None = None, model=None) -> int:
    parser = argparse.ArgumentParser(description="Score the document reader against the answer key.")
    parser.add_argument("--baseline", action="store_true", help="word search instead of AI")
    parser.add_argument("--folder", type=Path, default=DOCUMENTS_EVAL_DIR)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    model = model or Gemini()
    scores = []
    for path in sorted(args.folder.glob("*.json")):
        pages = documents.read(args.folder / path.stem).pages
        try:
            findings = baseline(pages) if args.baseline else requirements.find(pages, model)
        except ModelError as error:
            print(error, file=sys.stderr)
            return 2
        result = score(json.loads(path.read_text(encoding="utf-8")), findings)
        scores.append(result)
        print(f"{path.stem} ({len(pages)} pages): {len(result.pairs)} of {len(result.pairs) + len(result.missed)} found")
        for fact in result.missed:
            print(f"  missed: {fact['places'][0]['text']}")
        if not args.baseline:
            for line in result.wrong_details:
                print(f"  wrong detail: {line}")
            for f in result.unproven:
                print(f"  not proven ({f.problem}): {f.quote}")
            for f in result.extra:
                print(f"  extra: [{f.kind}] {f.quote}")

    found = sum(len(s.pairs) for s in scores)
    total = found + sum(len(s.missed) for s in scores)
    wrong = {fact["id"] + str(n) for n, s in enumerate(scores) for fact, f in s.pairs
             if any(getattr(f, name) != fact[name] for name in ("kind", "date", "amount", "must"))}
    print(f"\nFound: {found} of {total} ({found / total:.0%})")
    print(f"Extra findings, not in the answer key: {sum(len(s.extra) for s in scores)}")
    if not args.baseline:
        print(f"Kind, date, amount and must/optional all right: {found - len(wrong)} of {found}")
        print(f"Findings without proof, sent to a person: {sum(len(s.unproven) for s in scores)}")
        print(f"Calls to the AI model: {model.calls}")
    passed = found / total >= GOAL
    print(f"Goal of {GOAL:.0%}: {'reached' if passed else 'not reached'}")
    return 0 if passed or args.baseline else 1


if __name__ == "__main__":
    sys.exit(main())
