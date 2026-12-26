"""Makes a small database with one invented tender, to try the whole workflow.

python -m synth.demo
python -m tender_agent.run --db data/demo/tenders.db --runs data/demo/runs.db
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from tender_agent import store
from tender_agent.config import ROOT
from tender_agent.models import Tender

DEMO_DB = ROOT / "data" / "demo" / "tenders.db"


def main(path: Path = DEMO_DB) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    # The date in the invented documents is fixed. This one moves along, so the demo still works next year.
    deadline = max(datetime(2027, 1, 29, 11, tzinfo=timezone.utc), now + timedelta(days=30)).isoformat(timespec="seconds")
    tender = Tender(
        source="ted", notice_id="demo", version=1, procedure_id="demo", sent=now.isoformat(timespec="seconds"),
        title="Neuentwicklung und Betrieb des Bürgerportals der Stadt Beispielhausen",
        description="Das bestehende Portal stammt aus dem Jahr 2015 und bietet 34 Online-Dienste an, die in das neue Portal übernommen "
        "werden sollen. Die Beschäftigten der Verwaltung sollen Inhalte selbst pflegen können.",
        buyer="Stadt Beispielhausen", buyer_city="Beispielhausen", cpv_main="72000000", deadline_type="tender",
        first_deadline=deadline, last_deadline=deadline,
    )
    db = store.connect(path)
    store.save(db, tender)
    db.close()
    print(f"Saved one invented tender in {path}")


if __name__ == "__main__":
    main()
