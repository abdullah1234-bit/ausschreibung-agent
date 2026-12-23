"""Reads the company profile (profile.toml)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WordGroup:
    name: str
    points: float
    words: tuple[str, ...]


@dataclass(frozen=True)
class Profile:
    name: str
    cpv: tuple[str, ...]
    regions: tuple[str, ...]
    min_days_left: int
    max_value: float
    groups: tuple[WordGroup, ...]


def load(path: str | Path) -> Profile:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    filters = data["filters"]
    return Profile(
        name=data["name"],
        cpv=tuple(filters["cpv"]),
        regions=tuple(filters["regions"]),
        min_days_left=filters["min_days_left"],
        max_value=filters["max_value"],
        groups=tuple(
            WordGroup(name, group["points"], tuple(group["list"])) for name, group in data["words"].items()
        ),
    )
