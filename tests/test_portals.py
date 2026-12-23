"""Both portals, tested with the small real sample. No internet needed."""

import json
from types import SimpleNamespace

import pytest

from tender_agent import http, portal, ted
from tender_agent.config import SAMPLE_DIR
from tender_agent.http import PortalError

TED = {n["publication-number"]: n for n in json.loads((SAMPLE_DIR / "ted.json").read_text("utf-8"))}


def portal_file(start: str) -> bytes:
    return next((SAMPLE_DIR / "portal").glob(f"*/{start}*.xml")).read_bytes()


def test_ted_uses_the_bid_deadline_not_the_question_deadline():
    tender = ted.parse(TED["895394-2026"])
    assert tender.deadline_type == "tender"
    assert tender.last_deadline == "2027-01-12T08:00:00+00:00"
    assert tender.question_deadline == "2027-01-02T22:59:59+00:00"


def test_ted_two_step_tender():
    tender = ted.parse(TED["895645-2026"])
    assert tender.deadline_type == "request"
    assert tender.last_deadline == "2027-01-25T11:00:00+00:00"
    assert tender.buyer == "Informationsverarbeitung Leverkusen GmbH"
    assert tender.cpv_main == "72267000"
    assert tender.documents_url.startswith("https://www.vmp-rheinland.de/")
    assert tender.notice_url == "https://ted.europa.eu/de/notice/-/detail/895645-2026"


def test_ted_lots_and_missing_link():
    assert len(ted.parse(TED["848938-2026"]).lots) == 3
    assert ted.parse(TED["810275-2026"]).documents_url is None


def test_ted_lists_that_do_not_fit_the_lots_are_not_guessed():
    raw = {**TED["848938-2026"], "title-lot": {"deu": ["only one title"]}}
    assert [lot.title for lot in ted.parse(raw).lots] == [None, None, None]


def test_ted_fetch_reads_every_page(monkeypatch):
    pages = [
        {"notices": [1, 2], "totalNoticeCount": 3, "iterationNextToken": "next"},
        {"notices": [3], "totalNoticeCount": 3, "iterationNextToken": None},
    ]
    tokens = []

    def fake_call(method, url, json):
        tokens.append(json.get("iterationNextToken"))
        return SimpleNamespace(json=lambda: pages[len(tokens) - 1])

    monkeypatch.setattr(ted, "call", fake_call)
    assert ted.fetch() == [1, 2, 3]
    assert tokens == [None, "next"]


def test_portal_national_tender():
    tender = portal.parse(portal_file("98eecf5d"), published="2026-12-21")
    assert tender.legal_basis == "other"
    assert tender.buyer == "Landesamt für Steuern und Finanzen (ZeBS)"
    assert tender.last_deadline == "2027-01-19T09:00:00+00:00"
    assert tender.regions == ["DED41"]
    assert tender.documents_url.startswith("https://www.evergabe.sachsen.de/")


def test_portal_older_file_shape_has_the_buyer_inline():
    tender = portal.parse(portal_file("5412d2d9"))
    assert tender.buyer == "Bundesanstalt für Landwirtschaft und Ernährung (BLE)"
    assert tender.buyer_city == "Bonn"


def test_portal_cancelled_notice():
    assert portal.parse(portal_file("06eadddd")).cancelled


def test_portal_skips_contract_awards():
    assert portal.parse(portal_file("708761ef")) is None


def answer(status):
    return SimpleNamespace(ok=status == 200, status_code=status, text="")


def test_call_tries_again_when_the_portal_is_busy(monkeypatch):
    answers = [answer(429), answer(503), answer(200)]
    monkeypatch.setattr(http.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(http.requests, "request", lambda *a, **k: answers.pop(0))
    assert http.call("GET", "https://example.org").ok


def test_call_does_not_repeat_a_wrong_request(monkeypatch):
    answers = [answer(400), answer(200)]
    monkeypatch.setattr(http.requests, "request", lambda *a, **k: answers.pop(0))
    with pytest.raises(PortalError):
        http.call("GET", "https://example.org")
    assert len(answers) == 1
