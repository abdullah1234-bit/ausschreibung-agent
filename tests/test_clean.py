from tender_agent.clean import amount, day, german, is_it, link, text, to_utc


def test_text_collapses_spaces():
    assert text("  IT-\n  Service ") == "IT- Service"
    assert text("  ") is None


def test_german_is_preferred_then_english():
    assert german({"eng": "a", "deu": "b"}) == "b"
    assert german({"fra": "c", "eng": "a"}) == "a"
    assert german({}) is None


def test_day_drops_the_offset():
    assert day("2026-12-21+01:00") == "2026-12-21"
    assert day("soon") is None


def test_deadlines_become_utc():
    assert to_utc("2027-01-19+01:00", "10:00:00+01:00") == "2027-01-19T09:00:00+00:00"
    assert to_utc("2027-01-19T10:00:00+01:00") == "2027-01-19T09:00:00+00:00"
    assert to_utc("2027-01-19Z", "10:00:00Z") == "2027-01-19T10:00:00+00:00"


def test_missing_time_means_end_of_day_in_germany():
    assert to_utc("2027-01-19") == "2027-01-19T22:59:59+00:00"
    assert to_utc("2027-07-19") == "2027-07-19T21:59:59+00:00"  # summer time


def test_broken_dates_become_none():
    assert to_utc(None) is None
    assert to_utc("2027-02-31+01:00") is None


def test_amount_ignores_placeholders():
    assert amount("1440000.00") == 1440000
    assert amount("0") is None
    assert amount("1") is None
    assert amount(None) is None


def test_link_keeps_only_web_links():
    assert link("www.vergabe.de/x") == "https://www.vergabe.de/x"
    assert link("javascript:alert(1)") is None
    assert link("siehe Anlage") is None


def test_is_it():
    assert is_it(["45000000", "72200000"], ("72", "48"))
    assert not is_it(["45000000"], ("72", "48"))
