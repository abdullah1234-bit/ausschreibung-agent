"""Show the open tenders in the database, the next deadline first.

python -m tender_agent.show
python -m tender_agent.show --search cloud --limit 5
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import store
from .config import BERLIN, DB_PATH
from .models import Tender

KIND = {"tender": "Angebot", "request": "Teilnahmeantrag"}


def german_time(utc: str | None) -> str:
    return datetime.fromisoformat(utc).astimezone(BERLIN).strftime("%d.%m.%Y %H:%M") if utc else "?"


def describe(tender: Tender) -> str:
    due = german_time(tender.first_deadline)
    if tender.first_deadline != tender.last_deadline:
        due += f" to {german_time(tender.last_deadline)}, depends on the lot"
    lines = [
        tender.title,
        f"  Buyer:     {tender.buyer or '?'} ({tender.buyer_city or '?'})",
        f"  Deadline:  {due} ({KIND.get(tender.deadline_type, '?')})",
        f"  CPV:       {tender.cpv_main or '?'}   Lots: {len(tender.lots)}",
    ]
    if tender.value:
        lines.append(f"  Value:     {tender.value:,.0f} {tender.currency or ''}".rstrip())
    lines.append(f"  Documents: {tender.documents_url or '?'}")
    if tender.notice_url:
        lines.append(f"  Notice:    {tender.notice_url}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show open tenders.")
    parser.add_argument("--search", default="", help="a word in the title or description")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)
    if not args.db.exists():
        print("No database yet. Run this first: python -m tender_agent.load", file=sys.stderr)
        return 1

    word = args.search.casefold()
    found = [
        tender
        for tender in store.open_tenders(store.connect(args.db))
        if word in f"{tender.title} {tender.description or ''}".casefold()
    ]
    for tender in found[: args.limit]:
        print(describe(tender), end="\n\n")
    print(f"{min(len(found), args.limit)} of {len(found)} open tenders shown.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
