"""Small helpers that turn messy portal values into clean ones."""

import re
from datetime import datetime, time, timezone

from .config import BERLIN

_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}:\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$")
_TIME = re.compile(r"^(\d{2}:\d{2}:\d{2})(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?$")


def text(value) -> str | None:
    """Collapse spaces and line breaks. Empty text becomes None."""
    if value is None:
        return None
    return " ".join(str(value).split()) or None


def german(value):
    """TED returns {"deu": ...} per language. Prefer German, then English, then any."""
    if not isinstance(value, dict):
        return value
    for language in ("deu", "eng"):
        if value.get(language):
            return value[language]
    return next(iter(value.values()), None)


def day(value: str | None) -> str | None:
    """'2026-12-21+01:00' -> '2026-12-21'."""
    match = _DATE.match(value or "")
    return match[1] if match else None


def to_utc(date_value: str | None, time_value: str | None = None) -> str | None:
    """Join a date and a time and convert to UTC, so deadlines can be compared as text.

    A missing time means the end of that day. A missing offset means German time.
    """
    date_match = _DATE.match(date_value or "")
    if not date_match:
        return None
    time_match = _TIME.match(time_value or "")
    clock = (time_match and time_match[1]) or date_match[2]
    offset = (time_match and time_match[2]) or date_match[3]
    try:
        moment = datetime.combine(
            datetime.fromisoformat(date_match[1]).date(),
            time.fromisoformat(clock) if clock else time(23, 59, 59),
        )
        if offset:
            zone = datetime.fromisoformat(f"2000-01-01T00:00:00{offset.replace('Z', '+00:00')}").tzinfo
        else:
            zone = BERLIN
        return moment.replace(tzinfo=zone).astimezone(timezone.utc).isoformat()
    except ValueError:  # impossible values such as 2026-02-31
        return None


def amount(value) -> float | None:
    """Some buyers write 0 or 1 when they don't want to name a value. Treat that as unknown."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 1 < number < float("inf") else None


def unique(values) -> list:
    """Remove repeats and empty values, keep the order."""
    return list(dict.fromkeys(v for v in values if v))


def link(value) -> str | None:
    """Keep only real web links. Some buyers leave out the https://."""
    value = text(value)
    if not value or " " in value:
        return None
    if re.match(r"^https?://", value, re.I):
        return value
    return f"https://{value}" if re.match(r"^www\.", value, re.I) else None


def is_it(cpv_codes: list[str], prefixes: tuple[str, ...]) -> bool:
    return any(code.startswith(prefixes) for code in cpv_codes)
