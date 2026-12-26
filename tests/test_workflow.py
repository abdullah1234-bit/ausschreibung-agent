import re
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from synth import demo
from tender_agent import run, store
from tender_agent.config import DOCUMENTS_EVAL_DIR, PROFILE_PATH, ROOT
from tender_agent.model import ModelError
from tender_agent.models import Tender

FOLDER = str(DOCUMENTS_EVAL_DIR / "stadtportal")
SOON = (datetime.now(timezone.utc) + timedelta(days=40)).isoformat(timespec="seconds")
PORTAL = Tender(
    source="ted", notice_id="n1", version=1, procedure_id="p1", title="Neues Bürgerportal", sent="2026-12-01T10:00:00+00:00",
    cpv_main="72000000", regions=["DEA23"], first_deadline=SOON, last_deadline=SOON, documents_url="https://example.org/docs",
)
OTHER = replace(PORTAL, notice_id="n2", procedure_id="p2", title="Beratung")


class FakeModel:
    def __init__(self, error=None):
        self.calls = 0
        self.error = error

    def ask(self, rules, question, shape, think=False):
        self.calls += 1
        if self.error:
            raise self.error
        return {"findings": [], "answers": [], "hints": [], "checks": [], "sentences": []}


class Writer(FakeModel):
    """Writes one true and one invented sentence. The checker finds nothing wrong, so only code can stop the second one."""

    def __init__(self):
        super().__init__()
        self.questions = []

    def ask(self, rules, question, shape, think=False):
        reply = super().ask(rules, question, shape)
        kind = next(iter(shape["properties"]))
        if kind == "looks":
            return {"looks": [{"number": n, "holds": True, "difference": ""} for n in range(9)]}
        self.questions.append((kind, question))
        if kind == "sentences" and "REFUSED SENTENCES" not in question:
            reply["sentences"] = [
                {"section": "Unser Unternehmen", "text": "Wir haben 14 Entwickler.", "sources": ["entwicklung"]},
                {"section": "Unser Unternehmen", "text": "Wir haben 99 Büros.", "sources": ["firma"]},
            ]
        if kind == "checks":
            for number, proof in re.findall(r"^(\d+): .*\n.*\n  company: (.*)", question, re.M):
                parts = [{"statement": "", "proof": proof, "covered": True}]
                reply["checks"].append({"number": int(number), "parts": parts, "why": "", "verdict": "proven"})
        return reply


@pytest.fixture
def app(tmp_path, monkeypatch, capsys):
    """Runs the command with typed answers. Every call opens the files again, like a restart."""
    db_path = tmp_path / "tenders.db"
    files = ["--db", str(db_path), "--runs", str(tmp_path / "runs.db")]
    save(db_path, PORTAL, OTHER)

    def start(*answers, args=(), model=None):
        typed = iter(answers)
        monkeypatch.setattr("builtins.input", lambda question: next(typed, ""))
        code = run.main([*files, *args], model or FakeModel())
        out = capsys.readouterr()
        assert next(typed, None) is None, "not every answer was used"
        return code, out.out + out.err

    start.files, start.db = files, db_path
    return start


def save(path, *tenders):
    db = store.connect(path)
    for tender in tenders:
        store.save(db, tender)
    db.close()


def test_stop_and_continue_at_every_pause(app):
    code, out = app()
    assert code == 0 and "1. [" in out and "waits for you to pick" in out
    _, out = app("1")
    assert f'--db "{app.db}"' in out  # the hint to continue names the same files
    assert "https://example.org/docs" in out and "waits for the documents" in out
    model = FakeModel()
    _, out = app(FOLDER, model=model)
    assert "DATES" in out and "waits for your go or no-go" in out and model.calls > 0
    model = FakeModel()
    model = Writer()
    _, out = app("go, good fit", model=model)
    assert "waits for you to check the bid draft" in out
    assert [kind for kind, _ in model.questions] == ["sentences", "checks", "sentences"]  # the documents are not read twice
    model = FakeModel()
    _, out = app("approve", model=model)
    assert "Your decision: GO - Neues Bürgerportal" in out and model.calls == 0
    _, out = app(args=["--list"])
    assert "Run 1: finished: GO (good fit), bid draft saved - Neues Bürgerportal" in out


def test_only_checked_sentences_reach_the_files(app):
    app("1", FOLDER, "go", "approve", model=Writer())
    folder = app.db.parent / "bids" / "run-1"
    bid = (folder / "angebot-entwurf.md").read_text(encoding="utf-8")
    assert "14 Entwickler" in bid and "99 Büros" not in bid and "ENTWURF" in bid
    report = (folder / "check-report.txt").read_text(encoding="utf-8")
    assert "TAKEN OUT" in report and "99 Büros" in report and "the number 99 is not in the sources" in report


@pytest.mark.parametrize("answer", ["yes", "approve but change the prices", "change", "not approve", "go"])
def test_an_unclear_answer_never_approves(app, answer):
    _, out = app("1", FOLDER, "go", answer, model=Writer())
    assert "Please type approve, change" in out and "waits for you to check" in out
    assert not (app.db.parent / "bids").exists()


def test_change_writes_and_checks_again(app):
    model = Writer()
    _, out = app("1", FOLDER, "go", "change shorter please", model=model)
    assert "waits for you to check" in out
    kinds = [kind for kind, _ in model.questions if kind != "findings"]
    assert kinds == ["sentences", "checks", "sentences"] * 2
    assert "shorter please" in next(q for _, q in model.questions if "THE LAST VERSION" in q)


def test_the_demo_works_from_start_to_end(tmp_path, monkeypatch, capsys):
    demo.main(tmp_path / "demo.db")
    typed = iter(["1", FOLDER, "go", "approve"])
    monkeypatch.setattr("builtins.input", lambda question: next(typed, ""))
    assert run.main(["--db", str(tmp_path / "demo.db"), "--runs", str(tmp_path / "runs.db")], Writer()) == 0
    assert "Nothing was sent to anyone" in capsys.readouterr().out


def test_drop_saves_no_file(app):
    app("1", FOLDER, "go", "drop", model=Writer())
    assert "GO, bid draft dropped" in app(args=["--list"])[1]
    assert not (app.db.parent / "bids").exists()


def test_an_empty_draft_cannot_be_approved(app):
    _, out = app("1", FOLDER, "go", "approve")
    assert "nothing to approve" in out


def test_facts_that_changed_during_the_pause_are_checked_again(app, tmp_path):
    app("1", FOLDER, "go", model=Writer())
    changed = tmp_path / "profile.toml"
    changed.write_text(PROFILE_PATH.read_text(encoding="utf-8").replace("14 Personen sind", "9 Personen sind"), encoding="utf-8")
    _, out = app("approve", args=["--profile", str(changed)], model=Writer())
    assert "were checked again" in out and "the number 14 is not in the sources" in out
    assert not (tmp_path / "bids").exists()


def test_continues_in_a_really_new_process(app):
    def process(text, *args):
        command = [sys.executable, "-X", "utf8", "-m", "tender_agent.run", *app.files, *args]
        done = subprocess.run(command, input=text, capture_output=True, encoding="utf-8", cwd=ROOT, timeout=60)
        assert done.returncode == 0, done.stderr
        return done.stdout

    process("1\n")
    assert "Run 1: waits for the documents - Neues Bürgerportal" in process("", "--list")
    assert "put them in one folder" in process("")


@pytest.mark.parametrize("answer", ["0", "3", "-1", "x", "²", "go"])
def test_wrong_number_is_asked_again(app, answer):
    _, out = app(answer, "2")
    assert "from 1 to 2" in out and "Beratung" in out.split("from 1 to 2")[1]


def test_wrong_folder_is_asked_again(app, tmp_path):
    (tmp_path / "empty").mkdir()
    _, out = app("1", "nowhere", str(tmp_path / "empty"), f'"{FOLDER}"')
    assert "no folder named nowhere" in out and "No readable PDF text" in out and "go or no-go" in out


@pytest.mark.parametrize("answer, outcome", [
    ("no-go", "NO-GO -"), ("no go: turnover too low", "NO-GO (turnover too low)"), ("nogo", "NO-GO -"),
])
def test_decisions(app, answer, outcome):
    app("1", FOLDER, answer)
    assert f"finished: {outcome}" in app(args=["--list"])[1]


@pytest.mark.parametrize("answer", ["maybe", "no", "good", "not go", "going"])
def test_an_unclear_answer_is_never_a_decision(app, answer):
    _, out = app("1", FOLDER, answer)
    assert "Please type go, no-go or again" in out and "waits for your go" in out


def test_again_reads_the_documents_again(app):
    model = FakeModel()
    app("1", FOLDER, model=model)
    before = model.calls
    app("again", FOLDER, "no-go", model=model)
    assert model.calls == 2 * before


def test_picking_none_ends_the_run_and_the_next_one_is_new(app):
    assert "picked no tender" in app("none")[1]
    assert "Run 2" in app()[1]


@pytest.mark.parametrize("error", [ModelError("Google is busy"), KeyboardInterrupt()])
def test_a_failure_while_reading_keeps_your_answers(app, error):
    _, out = app("1", FOLDER, model=FakeModel(error))
    assert "--number 1" in out
    assert "in the middle of the step 'read'" in app(args=["--list"])[1]
    _, out = app()  # no question about the tender or the folder again
    assert "DATES" in out and "waits for your go or no-go" in out


def test_runs_do_not_mix(app):
    app("1")
    app("2", args=["--new"])
    _, out = app(args=["--list"])
    assert "Run 1: waits for the documents - Neues Bürgerportal" in out
    assert "Run 2: waits for the documents - Beratung" in out
    assert "Neues Bürgerportal" in app(args=["--number", "1"])[1]
    code, out = app(args=["--number", "9"])
    assert code == 1 and "no run 9" in out


def test_a_correction_during_the_pause_is_shown(app):
    app("1")
    later = (datetime.now(timezone.utc) + timedelta(days=60)).isoformat(timespec="seconds")
    save(app.db, replace(PORTAL, notice_id="n3", version=2, sent="2026-12-20T10:00:00+00:00", last_deadline=later))
    _, out = app()
    assert "published a correction" in out and "deadline changed" in out


def test_the_advice_is_shown_before_the_decision(app):
    _, out = app("1", FOLDER)
    assert "ADVICE: CLARIFY FIRST" in out  # nothing was found in the documents, and that is never a go


def test_a_deadline_that_passed_is_shown():
    picked = {"notice_id": "n1", "version": 1, "deadline": SOON}
    now = datetime.now(timezone.utc)
    assert run.news(picked, PORTAL, now) == []
    assert run.news(picked, PORTAL, now + timedelta(days=41)) == ["The deadline is over."]
    assert run.news(picked, replace(PORTAL, cancelled=True), now) == ["The buyer cancelled this tender."]


def test_nothing_that_fits_ends_the_run(app):
    db = store.connect(app.db)
    db.execute("DELETE FROM tenders")
    db.commit()
    db.close()
    assert "No open tender fits" in app()[1]
