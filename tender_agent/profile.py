"""Reads the company profile (profile.toml)."""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

NOT_A_FACT = re.compile(r"T|R\d+")

@dataclass(frozen=True)
class WordGroup:
    name: str
    points: float
    words: tuple[str, ...]


def german_number(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


@dataclass(frozen=True)
class Company:
    """What we may say about the company. Everything else counts as not proven."""

    employees: int | None = None
    certificates: tuple[str, ...] | None = None  # None = not filled in, () = we have none
    turnover: dict[str, float] = field(default_factory=dict)  # year -> EUR
    insurance: dict[str, float] = field(default_factory=dict)  # what is covered -> EUR
    texts: dict[str, str] = field(default_factory=dict)

    @property
    def facts(self) -> dict[str, str]:
        """Name -> German sentence. The numbers are written down once, and the sentences are made from them."""
        made = {}
        if self.employees:
            made["personal"] = f"Das Unternehmen hat {self.employees} fest angestellte Beschäftigte."
        if self.turnover:
            years = ", ".join(f"{german_number(value)} Euro im Jahr {year}" for year, value in sorted(self.turnover.items()))
            average = german_number(sum(self.turnover.values()) / len(self.turnover))
            made["umsatz"] = f"Der Jahresumsatz betrug netto {years}. Das sind im Durchschnitt {average} Euro pro Jahr."
        for number, (what, value) in enumerate(self.insurance.items(), 1):
            made[f"versicherung{number}"] = f"Die Haftpflichtversicherung deckt {what} bis {german_number(value)} Euro je Schadensfall."
        if self.certificates is not None:
            made["zertifikate"] = (
                f"Das Unternehmen ist zertifiziert nach {' und '.join(self.certificates)}. Weitere Zertifikate hat es nicht."
                if self.certificates else "Das Unternehmen hat keine Zertifikate."
            )
        return made | self.texts


@dataclass(frozen=True)
class Profile:
    name: str
    cpv: tuple[str, ...]
    regions: tuple[str, ...]
    min_days_left: int
    max_value: float
    groups: tuple[WordGroup, ...]
    company: Company = Company()


def load(path: str | Path) -> Profile:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    filters = data["filters"]
    company = data.get("company", {})
    if clash := [name for name in company.get("facts", {}) if NOT_A_FACT.fullmatch(name)]:
        raise ValueError(f"{path}: please rename the fact '{clash[0]}'. T and R1, R2 ... are used for the tender.")
    return Profile(
        name=data["name"],
        cpv=tuple(filters["cpv"]),
        regions=tuple(filters["regions"]),
        min_days_left=filters["min_days_left"],
        max_value=filters["max_value"],
        groups=tuple(
            WordGroup(name, group["points"], tuple(group["list"])) for name, group in data["words"].items()
        ),
        company=Company(
            employees=company.get("employees"),
            certificates=tuple(company["certificates"]) if "certificates" in company else None,
            turnover=company.get("turnover", {}),
            insurance=company.get("insurance", {}),
            texts=company.get("facts", {}),
        ),
    )
