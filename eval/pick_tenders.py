"""Picks the 30 test tenders and saves a copy of them in eval/tenders.json.

python eval/pick_tenders.py --force      # careful: old labels no longer fit after this

If we only picked tenders that our own ranking likes, the test would be too kind.
So we mix: its whole top 10, plus some from the middle, from the end, and some it filtered out.
Within each group, chance decides.
"""

import json
import random
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tender_agent import match, profile, store  # noqa: E402
from tender_agent.config import DB_PATH, EVAL_DIR, PROFILE_PATH  # noqa: E402

SEED = 2026


def main() -> None:
    target = EVAL_DIR / "tenders.json"
    if target.exists() and "--force" not in sys.argv:
        sys.exit(f"{target} already exists. Use --force to replace it.")
    company = profile.load(PROFILE_PATH)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    tenders = store.open_tenders(store.connect(DB_PATH), now)

    ranked = [m.tender for m in match.rank(tenders, company, now)[0]]
    filtered = [
        t for t in tenders if match.why_not(t, company, now) in ("other region", "other field (CPV)")
    ]
    chance = random.Random(SEED)
    picked, titles = [], set()
    for group, count in ((ranked[:10], 10), (ranked[10:40], 8), (ranked[40:], 6), (filtered, 6)):
        for tender in chance.sample(group, len(group)):
            if count and tender.title not in titles:  # a few buyers use one title for many tenders
                picked.append(tender)
                titles.add(tender.title)
                count -= 1
    chance.shuffle(picked)  # so the order gives no hint
    data = {"as_of": now.isoformat(), "tenders": [asdict(t) for t in picked]}
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(picked)} tenders saved in {target}")


if __name__ == "__main__":
    main()
