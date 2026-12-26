from dataclasses import replace
from datetime import datetime, timezone

import pytest

from tender_agent import advice, claims, draft, evaluate_bids, profile
from tender_agent.config import PROFILE_PATH
from tender_agent.draft import Sentence
from tender_agent.requirements import Finding

PROFILE = profile.load(PROFILE_PATH)
FACTS = PROFILE.company.facts
NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
BID = Finding("deadline", "bid_deadline", "Bid", "a.pdf", 1, "bis 29.01.2027", date="2027-01-29")
ISO = Finding("requirement", "certificate", "ISO", "a.pdf", 1, "Ein Zertifikat nach ISO/IEC 27001 ist Pflicht.")
STAFF = Finding("requirement", "staff", "Staff", "a.pdf", 1, "mind. 15 Beschäftigte im Jahresdurchschnitt")


class Fake:
    def __init__(self, **reply):
        self.reply, self.calls = {"answers": [], "hints": [], "checks": [], "sentences": []} | reply, 0

    def ask(self, rules, question, shape, think=False):
        self.calls += 1
        if "looks" in shape["properties"] and "looks" not in self.reply:
            return {"looks": [{"number": n, "holds": True, "difference": ""} for n in range(50)]}
        return self.reply


def answer(status, facts=("personal",), number=1):
    return {"number": number, "status": status, "facts": list(facts), "why": "because"}


def advise(*findings, model=None, not_read=(), now=NOW, notice=None):
    return advice.advise(list(findings), list(not_read), PROFILE, model or Fake(), now, notice)


def test_a_knock_out_needs_no_ai():
    model = Fake()
    result = advise(BID, ISO, STAFF, model=model)
    assert result.verdict == "no-go" and model.calls == 0 and result.not_checked == [2]


def test_all_proven_is_a_go_and_optional_points_do_not_matter():
    model = Fake(answers=[answer("met")])
    assert advise(BID, STAFF, replace(ISO, must=False), model=model).verdict == "go"


@pytest.mark.parametrize("answers", [
    [], [answer("met", [])], [answer("met", ["invented"])], [answer("not_met", [])], [answer("todo")], [answer("unclear")],
    [answer("met"), answer("not_met")], [answer("met", number=7)],
])
def test_an_answer_without_proof_is_never_a_yes(answers):
    assert advise(BID, STAFF, model=Fake(answers=answers)).verdict == "clarify"


@pytest.mark.parametrize("more", [
    {"not_read": ["scan.pdf"]},
    {"notice": "2027-02-01T11:00:00+00:00"},  # not the date in the documents
])
def test_open_questions_are_never_a_go(more):
    assert advise(BID, STAFF, model=Fake(answers=[answer("met")]), **more).verdict == "clarify"


@pytest.mark.parametrize("fits, status", [([True, True], "met"), ([True, False], "unclear")])
def test_references_are_counted_by_code(fits, status):
    names = ["ref_musterfurt", "ref_nordkreis"]
    tested = [{"fact": name, "comparison": "", "fits": fit} for name, fit in zip(names, fits)]
    asked = replace(STAFF, topic="references", quote="Mindestens zwei Portale mit mehr als 50.000 Nutzenden.")
    model = Fake(answers=[answer("met", names) | {"tested": tested, "needed": 2}])
    assert advise(BID, asked, model=model).points[-1].status == status


def test_too_little_insurance_is_no_knock_out():
    asked = replace(STAFF, topic="insurance", quote="Cyberschäden 500.000 Euro")
    assert advise(BID, asked, model=Fake(answers=[answer("not_met", ["versicherung1"])])).verdict == "clarify"


def test_the_report_names_what_the_draft_forgot():
    given = advise(BID, STAFF, model=Fake(answers=[answer("met")]))
    silent = [Sentence("Eignung", "Wir sitzen in Köln.", ["firma"], "proven")]
    assert "does not mention it (1)" in draft.check_report(silent, [BID, STAFF], given)
    said = [Sentence("Eignung", "Wir sind 25.", ["personal", "R1"], "proven")]
    assert "does not mention it" not in draft.check_report(said, [BID, STAFF], given)


def test_unproven_findings_and_missing_requirements_are_never_a_go():
    assert advise(BID).verdict == "clarify"
    assert advise(STAFF, model=Fake(answers=[answer("met", number=0)])).verdict == "clarify"  # no deadline
    assert advise(BID, replace(STAFF, problem="no quote")).verdict == "clarify"


@pytest.mark.parametrize("now, notice, status", [
    (datetime(2027, 1, 29, 22, 0, tzinfo=timezone.utc), None, "met"),  # 23:00 in Berlin, still the last day
    (datetime(2027, 1, 29, 23, 30, tzinfo=timezone.utc), None, "not_met"),
    (datetime(2027, 1, 30, 12, tzinfo=timezone.utc), "2027-02-10T11:00:00+00:00", "unclear"),  # a correction gave more time
])
def test_deadline(now, notice, status):
    assert advise(BID, now=now, notice=notice).points[0].status == status


def test_hints_with_invented_sources_are_dropped():
    hints = [{"side": "for", "text": "a", "sources": ["personal"]}, {"side": "for", "text": "b", "sources": ["x"]},
             {"side": "against", "text": "c", "sources": []}]
    assert [h["text"] for h in advise(BID, STAFF, model=Fake(answers=[answer("met")], hints=hints)).hints] == ["a"]


def part(proof, covered=True):
    return {"statement": "x", "proof": proof, "covered": covered}


@pytest.mark.parametrize("parts, fine", [
    ([part("ihren Sitz in Köln")], True),
    ([part("Sitz in Köln ... wurde 2012 gegründet.")], True),
    ([part("ihren Sitz in Köln"), part("", covered=False)], False),
    ([part("ihren Sitz in Bonn")], False),
    ([part("")], False),
    ([], False),
])
def test_the_checker_must_copy_its_proof_from_the_source(parts, fine):
    assert check("Wir sitzen in Köln.", ["firma"], parts=parts).passed == fine


def check(text, sources, verdict="proven", known=FACTS | evaluate_bids.DEMANDS, parts=None):
    parts = [part(known[sources[0]])] if parts is None and sources else parts
    model = Fake(checks=[{"number": 0, "why": "", "verdict": verdict, "parts": parts or []}])
    return claims.check([Sentence("", text, sources)], known, PROFILE.name, model)[0]


def test_code_overrules_an_ai_that_says_yes_to_everything():
    assert check("Wir haben 14 Entwickler.", ["entwicklung"]).passed
    assert not check("Wir haben 15 Entwickler.", ["entwicklung"]).passed
    assert not check("Unser Umsatz liegt bei mindestens 1.500.000 Euro.", ["R0"]).passed  # only the buyer's demand
    assert not check("Das Portal ist beliebt.", []).passed
    assert not check("Wir melden uns.", [], "promise").passed


@pytest.mark.parametrize("text, source, fine", [
    ("Der Umsatz beträgt 2,6 Mio. Euro.", "umsatz", True),
    ("Der Umsatz beträgt 2,7 Mio. Euro.", "umsatz", False),
    ("Wir haben vierzehn Entwickler und drei Hunde.", "entwicklung", False),
    ("In Betrieb seit Mai 2025.", "ref_musterfurt", True),
    ("In Betrieb seit Mai 2024.", "ref_musterfurt", False),
    ("In Betrieb seit 31.02.2025.", "ref_musterfurt", False),
    ("Rund 60000 Nutzende.", "ref_musterfurt", True),
    ("Wir nutzen AWS.", "hosting", False),
])
def test_numbers_dates_and_names_must_be_in_the_source(text, source, fine):
    assert (claims.doubt(Sentence("", text, [source]), FACTS, PROFILE.name) is None) == fine


def test_words_that_are_not_in_the_source_are_pointed_out():
    text = "Das Portal für den Landkreis Nordkreis betreiben wir seit September 2024."
    assert claims.new_words(Sentence("", text, [], evidence={"a": FACTS["ref_nordkreis"]})) == ["betreiben"]


def test_a_checker_that_forgets_a_sentence_lets_nothing_through():
    assert not claims.check([Sentence("", "Wir sitzen in Köln.", ["firma"])], FACTS, PROFILE.name, Fake())[0].passed


@pytest.mark.parametrize("looks", [[], [{"number": 0, "holds": False, "difference": "wrong"}]])
def test_the_second_look_can_stop_what_the_first_one_approved(looks):
    checks = [{"number": 0, "why": "", "verdict": "proven", "parts": [part("ihren Sitz in Köln")]}]
    model = Fake(checks=checks, looks=looks)
    assert not claims.check([Sentence("", "Wir sitzen in Köln.", ["firma"])], FACTS, PROFILE.name, model)[0].passed


def test_formal_rules_are_a_todo_whatever_topic_the_reader_chose():
    language = replace(STAFF, topic="legal", quote="Das Angebot muss in deutscher Sprache abgefasst sein.")
    clearance = replace(STAFF, topic="legal", quote="Alle Personen sind sicherheitsüberprüft.")
    model = Fake(answers=[answer("todo", [])])
    assert [advise(BID, f, model=model).points[-1].status for f in (language, clearance)] == ["todo", "unclear"]


def test_source_names_do_not_belong_in_the_text():
    assert "R12" in claims.doubt(Sentence("", "Wir erfüllen R12.", ["firma"]), FACTS, PROFILE.name)


def test_a_corrected_sentence_is_new_and_must_be_checked_again():
    old = [Sentence("Eignung", "a", ["firma"], "proven"), Sentence("Eignung", "b", ["firma"], "refused", "wrong")]
    new = draft.fix(old, FACTS, Fake(sentences=[{"number": 0, "text": "x", "sources": []}, {"number": 1, "text": "c", "sources": ["firma"]}]))
    assert new[0] == old[0] and (new[1].text, new[1].status) == ("c", "new")


def test_findings_without_proof_are_no_source():
    assert "R0" not in draft.sources(FACTS, [replace(STAFF, problem="x")], "")


def test_a_fact_cannot_have_the_name_of_a_requirement(tmp_path):
    path = tmp_path / "p.toml"
    path.write_text(PROFILE_PATH.read_text(encoding="utf-8").replace("firma =", "R1 ="), encoding="utf-8")
    with pytest.raises(ValueError, match="rename"):
        profile.load(path)


def test_the_test_set_uses_only_sources_that_exist_except_the_invented_one():
    known = FACTS | evaluate_bids.DEMANDS
    unknown = {s for row in evaluate_bids.cases("claims") for s in row["sources"] if s not in known}
    assert unknown == {"standort_berlin"}


def test_plain_code_refuses_no_right_sentence(capsys):
    assert evaluate_bids.main(["--no-ai"]) == 0
    assert "Right sentences that plain code refuses: 0 of" in capsys.readouterr().out
