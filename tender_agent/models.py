"""One shape for every tender, whichever portal it came from."""

from dataclasses import dataclass, field


@dataclass
class Lot:
    """A tender can be split into lots (Lose). You may bid on just one."""

    lot_id: str
    title: str | None = None
    description: str | None = None
    deadline: str | None = None  # UTC


@dataclass
class Tender:
    source: str  # "ted" or "portal"
    notice_id: str  # the same notice has the same id on both portals
    version: int
    procedure_id: str  # stays the same when a buyer publishes a correction
    title: str
    published: str | None = None  # 2026-12-21
    sent: str | None = None  # when the buyer sent this version, UTC. Newest wins.
    publication_number: str | None = None  # TED only, e.g. 895645-2026
    description: str | None = None
    buyer: str | None = None
    buyer_city: str | None = None
    cpv_main: str | None = None
    cpv_codes: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)  # NUTS codes, e.g. DED41
    procedure_type: str | None = None
    legal_basis: str | None = None  # "other" = national rules (mostly smaller tenders)
    # "tender" = hand in the full bid (Angebot)
    # "request" = first ask to take part (Teilnahmeantrag)
    deadline_type: str | None = None
    first_deadline: str | None = None  # lots can have different deadlines, all UTC
    last_deadline: str | None = None
    question_deadline: str | None = None  # last day for bidder questions, NOT the bid deadline
    value: float | None = None
    currency: str | None = None
    documents_url: str | None = None
    notice_url: str | None = None
    cancelled: bool = False
    lots: list[Lot] = field(default_factory=list)
