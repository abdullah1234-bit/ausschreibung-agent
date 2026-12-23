import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from tender_agent import evaluate, match, profile
from tender_agent.config import EVAL_DIR, PROFILE_PATH
from tender_agent.models import Lot, Tender
from tender_agent.profile import Profile, WordGroup

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
COMPANY = Profile(
    name="Test",
    cpv=("72",),
    regions=("DEA",),
    min_days_left=14,
    max_value=1_000_000,
    groups=(
        WordGroup("core", 3, ("web portal", "software entwicklung")),
        WordGroup("useful", 1, ("API",)),
        WordGroup("not_us", -3, ("lizenzen",)),
    ),
)


def tender(**changes) -> Tender:
    base = Tender(
        source="ted",
        notice_id="n",
        version=1,
        procedure_id="p",
        title="Etwas",
        cpv_main="72000000",
        regions=["DEA23", "DEU"],
        last_deadline=(NOW + timedelta(days=30)).isoformat(),
    )
    return replace(base, **changes)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({}, None),
        ({"cpv_main": "45000000"}, "other field (CPV)"),
        ({"regions": ["DE300", "DEU"]}, "other region"),
        ({"regions": ["DE300", "DEA11"]}, None),  # one of the places is ours
        ({"last_deadline": (NOW + timedelta(days=5)).isoformat()}, "too little time left"),
        ({"value": 2_000_000.0, "currency": "EUR"}, "too big"),
        ({"value": 2_000_000.0, "currency": "HUF"}, None),  # we don't convert money, so we keep it
    ],
)
def test_filters(changes, reason):
    assert match.why_not(tender(**changes), COMPANY, NOW) == reason


@pytest.mark.parametrize("regions", [[], ["DEU"], ["anyw"], ["DEZZZ", "DEU"]])
def test_missing_or_vague_data_does_not_hide_a_tender(regions):
    unknown = tender(regions=regions, cpv_main=None, last_deadline=None, value=None)
    assert match.why_not(unknown, COMPANY, NOW) is None


@pytest.mark.parametrize("title", ["Bürgerwebportal", "Web-Portal", "WEB PORTAL"])
def test_words_match_german_spellings(title):
    assert match.score(tender(title=title), COMPANY).words == {"core": ["web portal"]}


def test_short_words_must_stand_alone():
    assert match.score(tender(title="Kapital"), COMPANY).score == 0
    assert match.score(tender(title="REST-API"), COMPANY).score == 2


def test_title_counts_double_and_lots_are_read():
    in_title = tender(title="Softwareentwicklung")
    in_lot = tender(lots=[Lot("LOT-1", "Los 1", "Softwareentwicklung mit Lizenzen")])
    assert match.score(in_title, COMPANY).score == 6
    assert match.score(in_lot, COMPANY).score == 0  # 3 - 3


def test_rank_puts_the_best_first_and_counts_the_rest():
    good = tender(procedure_id="good", title="Webportal")
    bad = tender(procedure_id="bad", title="Lizenzen")
    far = tender(procedure_id="far", regions=["DE300"])
    matches, removed = match.rank([bad, far, good], COMPANY, NOW)
    assert [m.tender.procedure_id for m in matches] == ["good", "bad"]
    assert removed == {"other region": 1}


def test_example_profile_is_valid():
    company = profile.load(PROFILE_PATH)
    assert company.cpv and company.regions
    words = [word for group in company.groups for word in group.words]
    assert len(words) == len(set(words))


def test_hits():
    order = [str(n) for n in range(30)]
    assert evaluate.hits(order, {"0", "9", "10"}) == (2, 3)
    assert evaluate.hits(order, set(order[:20])) == (10, 10)


def test_evaluate_with_labels(tmp_path, capsys):
    tenders, as_of = evaluate.read_tenders(EVAL_DIR / "tenders.json")
    assert len({t.procedure_id for t in tenders}) == 30
    order = [m.tender.procedure_id for m in match.rank(tenders, profile.load(PROFILE_PATH), as_of)[0]]
    labels = tmp_path / "labels.json"

    def run(good: list[str]) -> int:
        labels.write_text(json.dumps({t.procedure_id: "yes" if t.procedure_id in good else "no" for t in tenders}))
        return evaluate.main(["--labels", str(labels)])

    assert run(order[:8]) == 0
    assert "8 of 8 possible" in capsys.readouterr().out
    assert run(order[-8:]) == 1  # all good ones ranked last
    assert run([]) == 2


def test_evaluate_says_when_labels_are_missing(tmp_path, capsys):
    assert evaluate.main(["--labels", str(tmp_path / "none.json")]) == 2
    assert "30 of 30" in capsys.readouterr().err
