"""How good is the ranking? Compare it with answers given by a person.

python -m tender_agent.evaluate

eval/tenders.json has 30 real tenders, eval/labels.json has a person's answer for each:
"yes" (good match), "no", or "unsure" (counts as not good).

Score = good matches in our top 10, divided by the good matches that could be there.
With 10 or more good ones, 8 of 10 is the goal. With only 6 good ones, the best is 6 of 6.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import match
from . import profile as profiles
from .config import EVAL_DIR, PROFILE_PATH
from .models import Lot, Tender

TOP = 10
GOAL = 0.8
ANSWERS = {"yes", "no", "unsure"}


def read_tenders(path: Path) -> tuple[list[Tender], datetime]:
    """The tenders, and the moment they were picked. We rank as if it were still that
    moment, or every tender would be "too late" a few weeks from now."""
    data = json.loads(path.read_text(encoding="utf-8"))
    tenders = [Tender(**{**row, "lots": [Lot(**lot) for lot in row["lots"]]}) for row in data["tenders"]]
    return tenders, datetime.fromisoformat(data["as_of"])


def read_labels(path: Path, tenders: list[Tender]) -> dict[str, str]:
    labels = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    wrong = {key: value for key, value in labels.items() if value not in ANSWERS}
    if wrong:
        raise ValueError(f"Labels must be yes, no or unsure: {wrong}")
    missing = [t.title for t in tenders if t.procedure_id not in labels]
    if missing:
        raise ValueError(f"{len(missing)} of {len(tenders)} tenders have no label yet in {path}")
    return labels


def hits(order: list[str], good: set[str]) -> tuple[int, int]:
    """(good ones in the top 10, the most that could be there)"""
    return len(good.intersection(order[:TOP])), min(TOP, len(good))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the ranking against labels made by a person.")
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    parser.add_argument("--tenders", type=Path, default=EVAL_DIR / "tenders.json")
    parser.add_argument("--labels", type=Path, default=EVAL_DIR / "labels.json")
    args = parser.parse_args(argv)

    tenders, as_of = read_tenders(args.tenders)
    try:
        labels = read_labels(args.labels, tenders)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    good = {key for key, answer in labels.items() if answer == "yes"}
    if not good:
        print("No tender is labelled yes, so there is nothing to score.", file=sys.stderr)
        return 2

    profile = profiles.load(args.profile)
    matches, _ = match.rank(tenders, profile, as_of)
    order = [m.tender.procedure_id for m in matches]
    for place, found in enumerate(matches, 1):
        if place == TOP + 1:
            print("--- top 10 ends here ---")
        print(f"{place:>2}. {labels[found.tender.procedure_id]:<6} {found.score:>4g}  {found.tender.title[:80]}")
    for tender in tenders:
        if tender.procedure_id not in order:
            reason = match.why_not(tender, profile, as_of)
            print(f" -  {labels[tender.procedure_id]:<6}       {tender.title[:60]} ({reason})")

    found, possible = hits(order, good)
    by_deadline = [t.procedure_id for t in sorted(tenders, key=lambda t: t.last_deadline or "")]
    print(f"\nGood matches in the top 10: {found} of {possible} possible ({len(good)} good ones in total)")
    print(f"For comparison, sorted by deadline only: {hits(by_deadline, good)[0]} of {possible}")
    passed = found / possible >= GOAL
    print(f"Goal of {GOAL:.0%}: {'reached' if passed else 'not reached'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
