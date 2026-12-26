"""The demo: four invented tenders, and AI answers that were saved once.

python -m synth.demo          # makes a small database, to try the whole workflow in the terminal with your own key
python -m tender_agent.run --db data/demo/tenders.db --runs data/demo/runs.db

The demo page (app.py) uses the same tenders. It runs the real program, but the answers of the AI come from
the folder demo_answers. So it needs no key and sends nothing. synth/record.py made these answers.
"""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tender_agent import profile, store, workflow
from tender_agent.config import DOCUMENTS_EVAL_DIR, PROFILE_PATH, ROOT
from tender_agent.model import Gemini, ModelError
from tender_agent.models import Tender

DEMO_DB = ROOT / "data" / "demo" / "tenders.db"
ANSWERS = ROOT / "demo_answers"
MODEL = "gemini-3.5-flash-lite"
# The day the answers were saved. For the demo page it is always this day, so the deadlines are never over.
TODAY = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)

# folder in eval/documents -> title, what the notice says, buyer, city, kind of deadline, deadline.
# The deadline is the one in the invented documents. The water company names two, the notice has the first one.
NOTICES = {
    "stadtportal": (
        "Neuentwicklung und Betrieb des Bürgerportals der Stadt Beispielhausen",
        "Das bestehende Portal stammt aus dem Jahr 2015 und bietet 34 Online-Dienste an, die in das neue Portal übernommen "
        "werden sollen. Die Beschäftigten der Verwaltung sollen Inhalte selbst pflegen können.",
        "Stadt Beispielhausen", "Beispielhausen", "tender", datetime(2027, 1, 29, 11, tzinfo=timezone.utc),
    ),
    "hochschule": (
        "Relaunch der Hochschulwebsite auf Basis von TYPO3",
        "Die Website umfasst etwa 6.000 Seiten in deutscher und englischer Sprache.",
        "Hochschule Musterstadt", "Musterstadt", "tender", datetime(2027, 1, 22, 10, tzinfo=timezone.utc),
    ),
    "wasserverband": (
        "Entwicklung eines Kundenportals",
        "Kundinnen und Kunden sollen Zählerstände melden, Rechnungen abrufen und Abschläge ändern können.",
        "Wasserverband Beispieltal", "Beispieltal", "tender", datetime(2027, 2, 5, 8, tzinfo=timezone.utc),
    ),
    "fachverfahren": (
        "Fachverfahren Wohngeld",
        "Das heutige Fachverfahren stammt aus dem Jahr 2009 und soll durch eine Webanwendung ersetzt werden.",
        "Landkreis Musterland", "Musterland", "request", datetime(2027, 2, 5, 13, tzinfo=timezone.utc),
    ),
}


class Replay(Gemini):
    """Gives the saved answers and never calls Gemini, even if there is a key."""

    def __init__(self):
        super().__init__(MODEL, ANSWERS)

    def _call(self, *args) -> dict:
        raise ModelError("The demo has only saved answers, and there is none for this step.")


def tenders(now: datetime) -> list[Tender]:
    made = []
    for name, (title, description, buyer, city, kind, deadline) in NOTICES.items():
        if deadline < now + timedelta(days=15):  # so that trying it in the terminal still works next year
            deadline = now + timedelta(days=30)
        due = deadline.isoformat(timespec="seconds")
        made.append(Tender(
            source="ted", notice_id=name, version=1, procedure_id=name, sent=TODAY.isoformat(timespec="seconds"), title=title,
            description=description, buyer=buyer, buyer_city=city, cpv_main="72000000", deadline_type=kind,
            first_deadline=due, last_deadline=due,
        ))
    return made


def documents(name: str) -> Path:
    return DOCUMENTS_EVAL_DIR / name


def save_tenders(path: Path, now: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)  # it holds only invented tenders
    db = store.connect(path)
    for tender in tenders(now):
        store.save(db, tender)
    db.close()


def build(model, folder: Path, saver, clock: Callable[[], datetime] = lambda: TODAY):
    """The real workflow, with the invented tenders, on the day the answers were saved."""
    path = folder / "tenders.db"
    if not path.exists():
        save_tenders(path, TODAY)
    return workflow.build(profile.load(PROFILE_PATH), model, path, saver, clock, folder / "bids")


def main(path: Path = DEMO_DB) -> None:
    save_tenders(path, datetime.now(timezone.utc))
    print(f"Saved {len(NOTICES)} invented tenders in {path}")


if __name__ == "__main__":
    main()
