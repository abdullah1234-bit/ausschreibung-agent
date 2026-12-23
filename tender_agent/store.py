"""Saves tenders in one SQLite file. No database server needed."""

import json
import sqlite3
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from .models import Lot, Tender

# One row per procedure (one real-world tender). When a buyer publishes a
# correction, it replaces the old row, so you never see an outdated deadline.
SCHEMA = """
CREATE TABLE IF NOT EXISTS tenders (
    procedure_id       TEXT PRIMARY KEY,
    source             TEXT NOT NULL,
    notice_id          TEXT NOT NULL,
    version            INTEGER NOT NULL,
    title              TEXT NOT NULL,
    published          TEXT,
    sent               TEXT,
    publication_number TEXT,
    description        TEXT,
    buyer              TEXT,
    buyer_city         TEXT,
    cpv_main           TEXT,
    cpv_codes          TEXT NOT NULL,  -- JSON list
    regions            TEXT NOT NULL,  -- JSON list
    procedure_type     TEXT,
    legal_basis        TEXT,
    deadline_type      TEXT,
    first_deadline     TEXT,
    last_deadline      TEXT,
    question_deadline  TEXT,
    value              REAL,
    currency           TEXT,
    documents_url      TEXT,
    notice_url         TEXT,
    cancelled          INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lots (
    procedure_id TEXT NOT NULL REFERENCES tenders ON DELETE CASCADE,
    lot_id       TEXT NOT NULL,
    title        TEXT,
    description  TEXT,
    deadline     TEXT,
    PRIMARY KEY (procedure_id, lot_id)
);
"""
COLUMNS = [f.name for f in fields(Tender) if f.name != "lots"]


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def _rank(sent: str | None, version: int, source: str) -> tuple:
    """Newest first. When both portals have the same notice, keep the TED copy,
    because it has a public web page we can link to."""
    return (sent or "", version, source == "ted")


def save(db: sqlite3.Connection, tender: Tender) -> str:
    """Returns "new", "updated", or "skipped" when we already have a newer one."""
    old = db.execute(
        "SELECT sent, version, source FROM tenders WHERE procedure_id = ?", (tender.procedure_id,)
    ).fetchone()
    if old and _rank(tender.sent, tender.version, tender.source) < _rank(*old):
        return "skipped"
    row = {name: getattr(tender, name) for name in COLUMNS}
    row["cpv_codes"] = json.dumps(tender.cpv_codes)
    row["regions"] = json.dumps(tender.regions)
    marks = ", ".join(f":{name}" for name in COLUMNS)
    with db:  # all or nothing
        db.execute("DELETE FROM tenders WHERE procedure_id = ?", (tender.procedure_id,))
        db.execute(f"INSERT INTO tenders ({', '.join(COLUMNS)}) VALUES ({marks})", row)
        db.executemany(
            "INSERT OR REPLACE INTO lots VALUES (:procedure_id, :lot_id, :title, :description, :deadline)",
            [{"procedure_id": tender.procedure_id, **asdict(lot)} for lot in tender.lots],
        )
    return "updated" if old else "new"


def _to_tender(db: sqlite3.Connection, row: sqlite3.Row) -> Tender:
    data = dict(row)
    data["cpv_codes"] = json.loads(data["cpv_codes"])
    data["regions"] = json.loads(data["regions"])
    data["cancelled"] = bool(data["cancelled"])
    lots = db.execute(
        "SELECT lot_id, title, description, deadline FROM lots WHERE procedure_id = ? ORDER BY lot_id",
        (data["procedure_id"],),
    )
    return Tender(**data, lots=[Lot(**lot) for lot in lots])


def open_tenders(db: sqlite3.Connection, now: datetime | None = None) -> list[Tender]:
    """Not cancelled, and at least one lot can still be bid on. Soonest first."""
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rows = db.execute(
        "SELECT * FROM tenders WHERE NOT cancelled AND last_deadline > ? ORDER BY last_deadline",
        (moment.isoformat(timespec="seconds"),),
    ).fetchall()
    return [_to_tender(db, row) for row in rows]


def get(db: sqlite3.Connection, procedure_id: str) -> Tender | None:
    row = db.execute("SELECT * FROM tenders WHERE procedure_id = ?", (procedure_id,)).fetchone()
    return _to_tender(db, row) if row else None
