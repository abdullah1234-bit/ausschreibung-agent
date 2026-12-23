"""TED, the EU tender portal. It has a search API, no key needed.

Docs: https://docs.ted.europa.eu/api/latest/search.html
"""

from .clean import amount, day, german, link, text, to_utc, unique
from .config import CPV_PREFIXES, TED_PAGE_SIZE, TED_URL
from .http import PortalError, call
from .models import Lot, Tender

# Careful: TED also has a field called just "deadline". That is the last day for
# bidder QUESTIONS (BT-13), often a week before the real one. We store it as
# question_deadline and never use it to decide whether a tender is still open.
TENDER_DATE = "deadline-receipt-tender-date-lot"
TENDER_TIME = "deadline-receipt-tender-time-lot"
REQUEST_DATE = "deadline-receipt-request-date-lot"
REQUEST_TIME = "deadline-receipt-request-time-lot"

FIELDS = [
    "notice-identifier", "notice-version", "procedure-identifier", "publication-number",
    "publication-date", "dispatch-date", "dispatch-time", "change-reason-code",
    "title-proc", "description-proc", "buyer-name", "buyer-city",
    "main-classification-proc", "classification-cpv", "place-of-performance",
    "procedure-type", "legal-basis", "identifier-lot", "title-lot", "description-lot",
    TENDER_DATE, TENDER_TIME, REQUEST_DATE, REQUEST_TIME, "deadline",
    "estimated-value-proc", "estimated-value-cur-proc", "document-url-lot", "links",
]  # fmt: skip


def build_query(prefixes: tuple[str, ...] = CPV_PREFIXES) -> str:
    codes = " ".join(f"{prefix}*" for prefix in prefixes)
    return (
        f"buyer-country=DEU AND classification-cpv IN ({codes}) AND form-type=competition "
        f"AND ({TENDER_DATE}>=today() OR {REQUEST_DATE}>=today() "
        # Cancelled notices may have no deadline. Fetch them too, so that a tender
        # we saved earlier does not stay "open" after the buyer cancels it.
        "OR (change-reason-code=cancel AND publication-date>=today(-90)))"
    )


def fetch(prefixes: tuple[str, ...] = CPV_PREFIXES) -> list[dict]:
    """Get every open German IT notice (and recent cancellations), page by page."""
    body = {
        "query": build_query(prefixes),
        "fields": FIELDS,
        "limit": TED_PAGE_SIZE,
        "scope": "ACTIVE",
        "paginationMode": "ITERATION",
    }
    notices: list[dict] = []
    while True:
        data = call("POST", TED_URL, json=body).json()
        if data.get("timedOut"):
            raise PortalError("TED stopped the search early, so the list would be incomplete.")
        page = data["notices"]
        notices += page
        token = data.get("iterationNextToken")
        if not page or not token or len(notices) >= data["totalNoticeCount"]:
            return notices
        body["iterationNextToken"] = token


def _list(value) -> list:
    value = german(value)
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _first(value):
    return next(iter(_list(value)), None)


def parse(raw: dict) -> Tender:
    """Turn one TED answer into a Tender."""
    if raw.get(REQUEST_DATE):
        kind, dates, times = "request", _list(raw[REQUEST_DATE]), _list(raw.get(REQUEST_TIME))
    else:
        kind, dates, times = "tender", _list(raw.get(TENDER_DATE)), _list(raw.get(TENDER_TIME))
    if len(times) != len(dates):  # can't tell which time belongs to which lot
        times = [None] * len(dates)
    deadlines = [to_utc(d, t) for d, t in zip(dates, times)]
    known = sorted(d for d in deadlines if d)

    # TED sends lots as separate lists. We only join a list when its length fits.
    lot_ids = _list(raw.get("identifier-lot"))

    def per_lot(values: list) -> list:
        return values if len(values) == len(lot_ids) else [None] * len(lot_ids)

    lots = [
        Lot(lot_id, text(title), text(description), deadline)
        for lot_id, title, description, deadline in zip(
            lot_ids,
            per_lot(_list(raw.get("title-lot"))),
            per_lot(_list(raw.get("description-lot"))),
            per_lot(deadlines),
        )
    ]
    questions = sorted(q for q in map(to_utc, _list(raw.get("deadline"))) if q)
    value = amount(_first(raw.get("estimated-value-proc")))
    number = raw["publication-number"]
    pages = (raw.get("links") or {}).get("html") or {}
    return Tender(
        source="ted",
        notice_id=raw["notice-identifier"].lower(),
        version=int(_first(raw.get("notice-version")) or 1),
        procedure_id=_first(raw.get("procedure-identifier")) or raw["notice-identifier"],
        title=text(_first(raw.get("title-proc"))) or "(ohne Titel)",
        published=day(raw.get("publication-date")),
        sent=to_utc(_first(raw.get("dispatch-date")), _first(raw.get("dispatch-time"))),
        publication_number=number,
        description=text(_first(raw.get("description-proc"))),
        buyer=text(_first(raw.get("buyer-name"))),
        buyer_city=text(_first(raw.get("buyer-city"))),
        cpv_main=_first(raw.get("main-classification-proc")),
        cpv_codes=unique(_list(raw.get("classification-cpv"))),
        regions=unique(_list(raw.get("place-of-performance"))),
        procedure_type=_first(raw.get("procedure-type")),
        legal_basis=_first(raw.get("legal-basis")),
        deadline_type=kind if known else None,
        first_deadline=known[0] if known else None,
        last_deadline=known[-1] if known else None,
        question_deadline=questions[0] if questions else None,
        value=value,
        currency=_first(raw.get("estimated-value-cur-proc")) if value else None,
        documents_url=next(filter(None, map(link, _list(raw.get("document-url-lot")))), None),
        notice_url=pages.get("DEU") or f"https://ted.europa.eu/de/notice/-/detail/{number}",
        cancelled="cancel" in _list(raw.get("change-reason-code")),
        lots=lots,
    )
