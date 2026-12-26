import json

import pymupdf
import pytest

from synth import generate
from tender_agent import documents, evaluate_documents, german, read, requirements
from tender_agent.config import DOCUMENTS_EVAL_DIR
from tender_agent.documents import Page
from tender_agent.model import Gemini, ModelError

TENDERS = sorted(p.stem for p in DOCUMENTS_EVAL_DIR.glob("*.json"))
PAGES = [
    Page("a.pdf", 1, "Angebotsfrist: 15.01.2027,\n12:00 Uhr. Der Umsatz muss mindestens 1,5 Mio. € betragen."),
    Page("a.pdf", 2, "Dem Angebot ist eine Referenzliste beizufügen."),
]


def raw(**changes) -> dict:
    return {
        "kind": "document", "topic": "other", "summary": "Reference list.", "file": "a.pdf", "page": 2,
        "quote": "Dem Angebot ist eine Referenzliste beizufügen.", "must": True, "date_text": None, "amount_text": None,
    } | changes


class FakeModel:
    """Answers from a function, so tests need no key and no internet."""

    calls = 0

    def __init__(self, answer):
        self.answer = answer

    def ask(self, rules, question, shape, think=False):
        self.calls += 1
        return {"findings": self.answer(question)}


@pytest.mark.parametrize("text, expected", [
    ("15.01.2027", "2027-01-15"),
    ("15. Januar 2027, 12:00 Uhr", "2027-01-15T12:00:00+01:00"),
    ("5. März 27 um 9 Uhr", "2027-03-05T09:00:00+01:00"),
    ("22.07.2027 um 11.00 Uhr", "2027-07-22T11:00:00+02:00"),
    ("01.02.2027, 24:00 Uhr", "2027-02-01T23:59:00+01:00"),
    ("31.02.2027", None),
    ("bald", None),
])
def test_german_dates(text, expected):
    assert german.moments(text) == ([expected] if expected else [])


@pytest.mark.parametrize("text, expected", [
    ("mindestens 1.500.000 Euro netto", 1_500_000),
    ("1,5 Mio. €", 1_500_000),
    ("4 Millionen Euro", 4_000_000),
    ("500 TEUR", 500_000),
    ("800.000,00 EUR", 800_000),
    ("99,- €", 99),
    ("drei Referenzen", None),
])
def test_german_amounts(text, expected):
    assert german.amounts(text) == ([expected] if expected else [])


def test_good_finding_is_proven_even_across_line_breaks():
    found = requirements.check(raw(kind="deadline", topic="bid_deadline", page=1,
                                   quote="Angebotsfrist: 15.01.2027, 12:00 Uhr", date_text="15.01.2027, 12:00 Uhr"), PAGES)
    assert found.proven and found.date == "2027-01-15T12:00:00+01:00"


@pytest.mark.parametrize("changes, problem", [
    ({"quote": "Der Bieter braucht ISO 27001."}, "not in the document"),
    ({"quote": "Dem"}, "not in the document"),
    ({"amount_text": "2 Mio. €"}, "amount '2 Mio. €' is not in the quote"),
    ({"kind": "deadline", "date_text": "16.01.2027", "page": 1, "quote": "Angebotsfrist: 15.01.2027, 12:00 Uhr."}, "not in the quote"),
    ({"kind": "deadline"}, "without a date"),
])
def test_invented_things_are_not_proven(changes, problem):
    assert problem in requirements.check(raw(**changes), PAGES).problem


@pytest.mark.parametrize("date_text", ["15. Januar 2027 um 12 Uhr", "15.01.2027"])
def test_date_written_differently_is_still_proven(date_text):
    found = requirements.check(raw(kind="deadline", page=1, quote="Angebotsfrist: 15.01.2027, 12:00 Uhr.",
                                   date_text=date_text), PAGES)
    assert found.proven and found.date == "2027-01-15T12:00:00+01:00"


def test_each_date_keeps_its_own_time():
    assert german.moments("vom 01.02.2027 bis 05.02.2027, 9:00 Uhr") == ["2027-02-01", "2027-02-05T09:00:00+01:00"]


def test_wrong_page_number_is_corrected():
    found = requirements.check(raw(page=1), PAGES)
    assert found.proven and found.page == 2


def test_two_dates_for_the_same_thing_are_reported():
    def deadline(day, page):
        return requirements.Finding("deadline", "bid_deadline", "", "a.pdf", page, "q", date=day)

    assert not requirements.conflicts([deadline("2027-01-15", 1), deadline("2027-01-15T12:00:00+01:00", 2)])
    assert "2027-01-14" in requirements.conflicts([deadline("2027-01-15", 1), deadline("2027-01-14", 2)])[0]


def test_long_documents_are_cut_into_whole_pages_and_few_parts():
    pages = [Page(name, n, "x" * 1000) for name in ("a.pdf", "b.pdf") for n in range(1, 41)]
    parts = documents.split(pages, 5000, max_parts=20)
    assert [p for part in parts for p in part] == pages
    assert len(parts) == 16 and all(len({p.file for p in part}) == 1 for part in parts)
    few = documents.split(pages, 5000, max_parts=3)
    assert len(few) <= 3 and [p for part in few for p in part] == pages


def test_what_could_not_be_read_is_named(tmp_path):
    with pymupdf.open() as pdf:
        pdf.new_page().draw_rect((10, 10, 50, 50))  # a page with a picture and no text
        pdf.new_page().insert_text((50, 50), "Die Angebotsfrist endet am 15.01.2027.")
        pdf.save(tmp_path / "scan.pdf")
        pdf.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    (tmp_path / "broken.pdf").write_bytes(b"hello")
    (tmp_path / "Preisblatt.xlsx").write_bytes(b"")
    found = documents.read(tmp_path)
    assert [(p.file, p.number) for p in found.pages] == [("scan.pdf", 2)]
    assert len(found.not_read) == 4


def test_no_key_gives_a_clear_message(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ModelError, match="aistudio"):
        Gemini(cache=None).ask("", "", {})


def test_the_same_question_is_asked_only_once(tmp_path, monkeypatch):
    model = Gemini(cache=tmp_path)
    monkeypatch.setattr(model, "_call", lambda *a: {"findings": []})
    model.ask("r", "q", {})
    monkeypatch.setattr(model, "_call", lambda *a: pytest.fail("asked again"))
    assert model.ask("r", "q", {}) == {"findings": []}


@pytest.mark.parametrize("tender", TENDERS)
def test_answer_key_fits_the_pdfs(tender):
    key = json.loads((DOCUMENTS_EVAL_DIR / f"{tender}.json").read_text(encoding="utf-8"))
    assert generate.answer_key(DOCUMENTS_EVAL_DIR / tender, generate.TENDERS[tender]) == key


def perfect_answers(question: str) -> list[dict]:
    """A fake model that knows the answer key."""
    answers = []
    for tender in TENDERS:
        for fact in json.loads((DOCUMENTS_EVAL_DIR / f"{tender}.json").read_text(encoding="utf-8")):
            for place in fact["places"]:
                if f"=== {place['file']} | {place['page']} ===" in question and requirements.plain(place["text"]) in requirements.plain(question):
                    answers.append(raw(
                        kind=fact["kind"], topic=fact["topic"], must=fact["must"], file=place["file"], page=place["page"],
                        quote=place["text"], date_text=place["text"] if fact["date"] else None,
                        amount_text=place["text"] if fact["amount"] else None,
                    ))
    return answers


def test_perfect_model_scores_100_percent(capsys):
    model = FakeModel(perfect_answers)
    assert evaluate_documents.main([], model) == 0
    out = capsys.readouterr().out
    assert "(100%)" in out and "wrong detail" not in out and "extra:" not in out and "not proven" not in out
    assert model.calls <= 40


def test_model_that_finds_nothing_fails(capsys):
    assert evaluate_documents.main([], FakeModel(lambda q: [])) == 1
    assert "(0%)" in capsys.readouterr().out


def test_one_finding_counts_for_one_fact_only():
    fact = {"id": "a", "kind": "document", "places": [{"file": "a.pdf", "page": 2, "text": PAGES[1].text}]}
    result = evaluate_documents.score([fact, fact | {"id": "b"}], [requirements.check(raw(), PAGES)])
    assert result.found == 0.5


def test_report_shows_page_and_conflict(capsys):
    assert read.main([str(DOCUMENTS_EVAL_DIR / "wasserverband")], FakeModel(perfect_answers)) == 0
    out = capsys.readouterr().out
    assert "2,500,000 EUR" in out and "B_Teilnahmebedingungen.pdf, page 1" in out
    assert "different dates" in out and "2027-02-05" in out
