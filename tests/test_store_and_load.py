from dataclasses import replace
from datetime import datetime, timezone

import pytest

from tender_agent import load, show, store
from tender_agent.http import PortalError
from tender_agent.models import Lot, Tender

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
TENDER = Tender(
    source="ted",
    notice_id="a",
    version=1,
    procedure_id="p1",
    title="Cloud",
    sent="2026-12-10T10:00:00+00:00",
    cpv_codes=["72000000"],
    first_deadline="2026-12-20T10:00:00+00:00",
    last_deadline="2027-01-20T10:00:00+00:00",
    lots=[Lot("LOT-0001", "A"), Lot("LOT-0002", "B")],
)
CORRECTION = replace(
    TENDER, notice_id="b", sent="2026-12-15T10:00:00+00:00", title="Cloud (neu)", lots=TENDER.lots[:1]
)


@pytest.fixture
def db():
    return store.connect(":memory:")


def test_what_goes_in_comes_out(db):
    assert store.save(db, TENDER) == "new"
    assert store.get(db, "p1") == TENDER


def test_correction_replaces_the_old_notice_in_any_order(db):
    store.save(db, TENDER)
    assert store.save(db, CORRECTION) == "updated"
    assert store.save(db, TENDER) == "skipped"
    assert store.get(db, "p1") == CORRECTION


def test_same_notice_on_both_portals_is_one_tender(db):
    store.save(db, replace(TENDER, source="portal"))
    store.save(db, TENDER)
    assert store.save(db, replace(TENDER, source="portal")) == "skipped"
    assert store.get(db, "p1").source == "ted"


def test_open_means_one_lot_is_still_open_and_not_cancelled(db):
    store.save(db, TENDER)  # one lot has ended, one is open
    store.save(db, replace(TENDER, procedure_id="p2", last_deadline="2026-12-22T10:00:00+00:00"))
    store.save(db, replace(TENDER, procedure_id="p3", cancelled=True))
    store.save(db, replace(TENDER, procedure_id="p4", last_deadline=None))
    assert [t.procedure_id for t in store.open_tenders(db, NOW)] == ["p1"]


def test_sample_loads_offline_and_twice_gives_no_doubles(tmp_path, capsys):
    path = tmp_path / "new folder" / "tenders.db"
    assert load.main(["--sample", "--db", str(path)]) == 0
    assert load.main(["--sample", "--db", str(path)]) == 0
    tenders = store.open_tenders(store.connect(path), NOW)
    # 6 TED notices, two of them the same tender with a new deadline, plus 2 from the German portal
    assert len(tenders) == 7
    corrected = next(t for t in tenders if t.title.startswith("DataMon"))
    assert corrected.publication_number == "897850-2026"
    assert corrected.last_deadline == "2027-01-18T09:00:00+00:00"


def test_one_broken_notice_does_not_stop_the_load():
    problems = []
    assert list(load.from_portal("2026-12-21", {"bad.xml": b"<broken"}, problems)) == []
    assert list(load.from_ted([{}], problems)) == []
    assert len(problems) == 2


def test_one_portal_down_still_loads_the_other(monkeypatch, tmp_path, capsys):
    def down():
        raise PortalError("TED is down")

    xml = next((load.SAMPLE_DIR / "portal").glob("*/98eecf5d*.xml")).read_bytes()
    monkeypatch.setattr(load.ted, "fetch", down)
    monkeypatch.setattr(load.portal, "fetch_day", lambda day: {"a.xml": xml})
    path = tmp_path / "t.db"
    assert load.main(["--days", "2", "--db", str(path)]) == 1
    output = capsys.readouterr()
    assert "1 tenders saved" in output.out
    assert "TED is down" in output.err


def test_show_prints_german_time():
    text = show.describe(TENDER)
    assert "20.12.2026 11:00 to 20.01.2027 11:00" in text
