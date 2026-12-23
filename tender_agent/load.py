"""Load tenders from both portals into the database.

python -m tender_agent.load              # live data, last 14 days from the German portal
python -m tender_agent.load --days 3     # quicker
python -m tender_agent.load --sample     # offline, uses sample_data/
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from . import portal, store, ted
from .clean import is_it
from .config import BERLIN, CPV_PREFIXES, DB_PATH, PORTAL_DAYS, SAMPLE_DIR
from .http import PortalError
from .models import Tender


def from_ted(notices: Iterable[dict], problems: list[str]) -> Iterator[Tender]:
    for raw in notices:
        try:
            yield ted.parse(raw)
        except Exception as error:  # one broken notice must not stop the load
            problems.append(f"TED {raw.get('publication-number')}: {error!r}")


def from_portal(day: str, files: dict[str, bytes], problems: list[str]) -> Iterator[Tender]:
    for name, xml in files.items():
        try:
            tender = portal.parse(xml, published=day)
        except Exception as error:
            problems.append(f"Portal {name}: {error!r}")
            continue
        if tender and is_it(tender.cpv_codes, CPV_PREFIXES):
            yield tender


def save_all(db, label: str, tenders: Iterable[Tender]) -> None:
    counts = Counter(store.save(db, tender) for tender in tenders)
    print(
        f"{label}: {counts.total()} IT notices "
        f"({counts['new']} new, {counts['updated']} updated, {counts['skipped']} already have it or a newer one)"
    )


def load_sample(db, problems: list[str]) -> None:
    notices = json.loads((SAMPLE_DIR / "ted.json").read_text(encoding="utf-8"))
    save_all(db, "TED sample", from_ted(notices, problems))
    for folder in sorted((SAMPLE_DIR / "portal").iterdir()):
        files = {path.name: path.read_bytes() for path in sorted(folder.glob("*.xml"))}
        save_all(db, f"German portal sample {folder.name}", from_portal(folder.name, files, problems))


def load_live(db, days: int, problems: list[str]) -> None:
    try:
        save_all(db, "TED", from_ted(ted.fetch(), problems))
    except PortalError as error:
        problems.append(str(error))

    today = datetime.now(BERLIN).date()
    dates = [today - timedelta(n) for n in range(days, 0, -1)]  # oldest first, today is not allowed
    with ThreadPoolExecutor(max_workers=3) as pool:  # a few at a time, to be polite
        waiting = [(date.isoformat(), pool.submit(portal.fetch_day, date)) for date in dates]
        for day, download in waiting:
            try:
                save_all(db, f"German portal {day}", from_portal(day, download.result(), problems))
            except PortalError as error:
                problems.append(str(error))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load German IT tenders into SQLite.")
    parser.add_argument("--sample", action="store_true", help="use the small offline sample")
    parser.add_argument("--days", type=int, default=PORTAL_DAYS, help="past days from the German portal")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    problems: list[str] = []
    db = store.connect(args.db)
    if args.sample:
        load_sample(db, problems)
    else:
        load_live(db, args.days, problems)

    total = db.execute("SELECT COUNT(*) FROM tenders").fetchone()[0]
    print(f"\n{total} tenders saved, {len(store.open_tenders(db))} still open. File: {args.db}")
    for problem in problems:
        print(f"Problem: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
