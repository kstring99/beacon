"""Shared data models for Beacon."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path


class EventCategory(str, Enum):
    MATERIAL = "MATERIAL"
    STRATEGIC = "STRATEGIC"
    ROUTINE = "ROUTINE"


class ImpactScore(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass
class Event:
    source: str  # "sec", "news", "patent", "jobs"
    title: str
    date: str  # ISO format date string
    url: str = ""
    description: str = ""
    category: EventCategory = EventCategory.ROUTINE
    impact: ImpactScore = ImpactScore.LOW
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["category"] = self.category.value
        d["impact"] = self.impact.value
        return d


@dataclass
class Company:
    name: str
    ticker: str
    cik: str = ""
    aliases: list[str] = field(default_factory=list)
    sector: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> Company:
        return cls(
            name=data["name"],
            ticker=data["ticker"],
            cik=data.get("cik", ""),
            aliases=data.get("aliases", []),
            sector=data.get("sector", ""),
        )


COMPANIES_PATH = Path(__file__).parent / "companies.json"


def load_companies() -> dict[str, Company]:
    """Load companies from companies.json, keyed by ticker."""
    if not COMPANIES_PATH.exists():
        return {}
    data = json.loads(COMPANIES_PATH.read_text())
    return {c["ticker"]: Company.from_dict(c) for c in data.get("companies", [])}


def save_company(company: Company) -> None:
    """Add or update a company in companies.json."""
    if COMPANIES_PATH.exists():
        data = json.loads(COMPANIES_PATH.read_text())
    else:
        data = {"companies": []}

    companies = data["companies"]
    for i, c in enumerate(companies):
        if c["ticker"] == company.ticker:
            companies[i] = asdict(company)
            break
    else:
        companies.append(asdict(company))

    COMPANIES_PATH.write_text(json.dumps(data, indent=2) + "\n")
