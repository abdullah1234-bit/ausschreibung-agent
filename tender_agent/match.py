"""Find the open tenders that fit the company profile. Plain code, no AI.

python -m tender_agent.match                  # the 10 best matches, with the reasons
python -m tender_agent.match --limit 30
python -m tender_agent.match --profile my_company.toml

Two steps:
1. Filters throw out tenders we can't or won't bid on (code, region, deadline, value).
2. Ranking gives points for words from the profile. A word in the title counts double.
"""

import argparse
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from . import profile as profiles
from . import show, store
from .config import DB_PATH, PROFILE_PATH
from .models import Tender
from .profile import Profile

TITLE_FACTOR = 2
SHORT_WORD = 5  # words up to this length must stand alone


@dataclass
class Match:
    tender: Tender
    score: float
    words: dict[str, list[str]] = field(default_factory=dict)  # group name -> words found


def exact_regions(tender: Tender) -> list[str]:
    """Drop codes that only say "somewhere in Germany": DEU, DEZZZ, anyw."""
    return [code for code in tender.regions if len(code) > 3 and "Z" not in code and code != "anyw"]


def why_not(tender: Tender, profile: Profile, now: datetime) -> str | None:
    """The first filter this tender breaks, or None. Missing data never breaks a filter:
    we would rather show one tender too many than hide a good one."""
    if tender.cpv_main and not tender.cpv_main.startswith(profile.cpv):
        return "other field (CPV)"
    regions = exact_regions(tender)
    if regions and not any(code.startswith(profile.regions) for code in regions):
        return "other region"
    if tender.last_deadline:
        if datetime.fromisoformat(tender.last_deadline) < now + timedelta(days=profile.min_days_left):
            return "too little time left"
    if tender.value and tender.currency in (None, "EUR") and tender.value > profile.max_value:
        return "too big"
    return None


@lru_cache(maxsize=None)
def pattern(word: str) -> re.Pattern:
    body = r"[\s-]*".join(re.escape(part) for part in word.casefold().split())
    return re.compile(rf"\b{body}\b" if len(word) <= SHORT_WORD else body)


def score(tender: Tender, profile: Profile) -> Match:
    title = tender.title.casefold()
    lots = " ".join(f"{lot.title or ''} {lot.description or ''}" for lot in tender.lots)
    text = f"{tender.description or ''} {lots}".casefold()
    match = Match(tender, 0)
    for group in profile.groups:
        for word in group.words:
            if pattern(word).search(title):
                match.score += TITLE_FACTOR * group.points
            elif pattern(word).search(text):
                match.score += group.points
            else:
                continue
            match.words.setdefault(group.name, []).append(word)
    return match


def rank(tenders: Iterable[Tender], profile: Profile, now: datetime) -> tuple[list[Match], Counter]:
    """Returns the matches, best first, and how many tenders each filter removed."""
    removed: Counter = Counter()
    matches = []
    for tender in tenders:
        reason = why_not(tender, profile, now)
        if reason:
            removed[reason] += 1
        else:
            matches.append(score(tender, profile))
    # Same score: the earlier deadline first. The id makes the order the same every time.
    matches.sort(key=lambda m: (-m.score, m.tender.last_deadline or "", m.tender.procedure_id))
    return matches, removed


def describe(place: int, match: Match) -> str:
    found = "; ".join(f"{name}: {', '.join(words)}" for name, words in match.words.items())
    return f"{place}. [{match.score:g} points] {show.describe(match.tender)}\n  Why:       {found or 'no words found'}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rank open tenders for a company profile.")
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)
    if not args.db.exists():
        print("No database yet. Run this first: python -m tender_agent.load", file=sys.stderr)
        return 1

    profile = profiles.load(args.profile)
    now = datetime.now(timezone.utc)
    tenders = store.open_tenders(store.connect(args.db), now)
    matches, removed = rank(tenders, profile, now)
    for place, match in enumerate(matches[: args.limit], 1):
        print(describe(place, match), end="\n\n")
    print(f"{profile.name}: {len(tenders)} open tenders, {len(matches)} pass the filters.")
    for reason, count in removed.most_common():
        print(f"  {count} removed: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
