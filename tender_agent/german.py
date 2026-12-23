"""Turns German dates and amounts into values that code can compare."""

import re
from datetime import date, datetime, time

from .config import BERLIN

_MONTHS = {
    name: number
    for number, names in enumerate(
        ["januar jan jänner", "februar feb", "märz mär mrz", "april apr", "mai", "juni jun", "juli jul",
         "august aug", "september sep sept", "oktober okt", "november nov", "dezember dez"], 1
    )
    for name in names.split()
}
_DATE = re.compile(r"\b(\d{1,2})\.\s*(?:(\d{1,2})\.|([A-Za-zäÄ]+)\.?)\s*(\d{4}|\d{2})\b")
_CLOCK = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*Uhr|\b(\d{1,2}):(\d{2})\b")
_AMOUNT = re.compile(
    r"(\d{1,3}(?:[. ]\d{3})+|\d+)(?:,(\d+|-+))?\s*(Millionen|Million|Mio\.?|Tausend|Tsd\.?|T)?\s*(?:€|EUR\b|Euro\b|TEUR\b)", re.I
)


def moment(text: str | None) -> str | None:
    """'15. Januar 2027, 12:00 Uhr' -> '2027-01-15T12:00:00+01:00'. No time -> '2027-01-15'."""
    match = _DATE.search(text or "")
    if not match:
        return None
    month = int(match[2]) if match[2] else _MONTHS.get(match[3].lower())
    year = int(match[4]) + (2000 if len(match[4]) == 2 else 0)
    if not month:
        return None
    clock = _CLOCK.search(text, match.end())
    try:
        day = date(year, month, int(match[1]))
        if not clock:
            return day.isoformat()
        hour, minute = int(clock[1] or clock[3]), int(clock[2] or clock[4] or 0)
        if (hour, minute) == (24, 0):  # "24:00 Uhr" is the end of that day
            hour, minute = 23, 59
        return datetime.combine(day, time(hour, minute), tzinfo=BERLIN).isoformat()
    except ValueError:  # impossible values such as 31.02.2027
        return None


def euros(text: str | None) -> float | None:
    """'1,5 Mio. €' -> 1500000.0"""
    match = _AMOUNT.search(text or "")
    if not match:
        return None
    number = float(re.sub(r"[. ]", "", match[1]) + "." + (match[2] or "0").replace("-", "0"))
    unit = (match[3] or "").lower()
    if unit.startswith("mi"):
        number *= 1_000_000
    elif unit or "teur" in match[0].lower():
        number *= 1_000
    return round(number, 2)
