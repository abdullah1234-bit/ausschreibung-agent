"""oeffentlichevergabe.de, the German portal. It also has smaller, national tenders.

There is no search. You download a zip with all notices of one day (CC0 licence) and
filter them yourself. We use the eForms XML files, because the portal's CSV and OCDS
files leave out the bid deadline.
"""

import io
import xml.etree.ElementTree as ET
import zipfile
from datetime import date

from .clean import amount, day, link, text, to_utc, unique
from .config import PORTAL_URL
from .http import call
from .models import Lot, Tender

# The namespaces used in eForms XML files.
NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "efac": "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1",
    "efbc": "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1",
}
CONTRACT_NOTICE = "{urn:oasis:names:specification:ubl:schema:xsd:ContractNotice-2}ContractNotice"


def fetch_day(published: date) -> dict[str, bytes]:
    """Download one day. Returns {file name: XML}. The day must be in the past."""
    params = {"pubDay": published.isoformat(), "format": "eforms.zip"}
    response = call("GET", PORTAL_URL, params=params)
    if not response.content:
        return {}
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return {n: archive.read(n) for n in archive.namelist() if n.endswith(".xml")}


def _find(node, path: str) -> str | None:
    return text(node.findtext(path, namespaces=NS)) if node is not None else None


def _all(node, path: str) -> list[str]:
    return unique(text(found.text) for found in node.iterfind(path, NS))


def _period(process, name: str) -> str | None:
    base = f"cac:{name}/cbc:"
    return to_utc(_find(process, base + "EndDate"), _find(process, base + "EndTime"))


def _name_and_city(node) -> tuple[str | None, str | None]:
    city = _find(node, "cac:PostalAddress/cbc:CityName")
    return _find(node, "cac:PartyName/cbc:Name"), city


def _buyer(root) -> tuple[str | None, str | None]:
    """The notice names the buyer by an id such as ORG-0001. Look the id up.
    Older files write the name directly into the notice instead."""
    party = root.find("cac:ContractingParty/cac:Party", NS)
    wanted = _find(party, "cac:PartyIdentification/cbc:ID")
    for company in [*root.iterfind(".//efac:Company", NS), *root.iterfind(".//efac:TouchPoint", NS)]:
        if wanted and _find(company, "cac:PartyIdentification/cbc:ID") == wanted:
            return _name_and_city(company)
    return _name_and_city(party)


def parse(xml: bytes, published: str | None = None) -> Tender | None:
    """Turn one eForms file into a Tender. Returns None for other notice types,
    such as contract awards. `published` is the day the file was listed under."""
    root = ET.fromstring(xml)
    if root.tag != CONTRACT_NOTICE:
        return None

    lots, kinds, questions, links = [], [], [], []
    for node in root.iterfind("cac:ProcurementProjectLot", NS):
        process = node.find("cac:TenderingProcess", NS)
        request = _period(process, "ParticipationRequestReceptionPeriod")
        deadline = request or _period(process, "TenderSubmissionDeadlinePeriod")
        if deadline:
            kinds.append("request" if request else "tender")
        questions.append(_period(process, "AdditionalInformationRequestPeriod"))
        links += _all(
            node,
            "cac:TenderingTerms/cac:CallForTendersDocumentReference"
            "/cac:Attachment/cac:ExternalReference/cbc:URI",
        )
        project = node.find("cac:ProcurementProject", NS)
        lots.append(
            Lot(
                _find(node, "cbc:ID") or f"LOT-{len(lots) + 1:04d}",
                _find(project, "cbc:Name"),
                _find(project, "cbc:Description"),
                deadline,
            )
        )
    known = sorted(lot.deadline for lot in lots if lot.deadline)
    questions = sorted(filter(None, questions))

    project = root.find("cac:ProcurementProject", NS)
    money = "cac:RequestedTenderTotal/cbc:EstimatedOverallContractAmount"
    value = amount(_find(project, money))
    value_node = project.find(money, NS) if value else None
    notice_id = _find(root, "cbc:ID")
    buyer, city = _buyer(root)
    # Old and new files use different namespaces for this code, so accept any.
    reasons = _all(root, ".//efac:ChangeReason/{*}ReasonCode")
    return Tender(
        source="portal",
        notice_id=notice_id.lower(),
        version=int(_find(root, "cbc:VersionID") or 1),
        procedure_id=_find(root, "cbc:ContractFolderID") or notice_id,
        title=_find(project, "cbc:Name") or "(ohne Titel)",
        published=published or day(_find(root, "cbc:IssueDate")),
        sent=to_utc(_find(root, "cbc:IssueDate"), _find(root, "cbc:IssueTime")),
        description=_find(project, "cbc:Description"),
        buyer=buyer,
        buyer_city=city,
        cpv_main=_find(project, "cac:MainCommodityClassification/cbc:ItemClassificationCode"),
        cpv_codes=_all(root, ".//cbc:ItemClassificationCode[@listName='cpv']"),
        regions=_all(root, ".//cac:RealizedLocation/cac:Address/cbc:CountrySubentityCode"),
        procedure_type=_find(root, "cac:TenderingProcess/cbc:ProcedureCode"),
        legal_basis=_find(root, "cbc:RegulatoryDomain"),
        deadline_type=kinds[0] if kinds else None,
        first_deadline=known[0] if known else None,
        last_deadline=known[-1] if known else None,
        question_deadline=questions[0] if questions else None,
        value=value,
        currency=value_node.get("currencyID") if value_node is not None else None,
        documents_url=next(filter(None, map(link, links)), None),
        cancelled="cancel" in reasons,
        lots=lots,
    )
