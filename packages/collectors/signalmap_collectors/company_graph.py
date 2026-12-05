"""Automotive company graph and conservative public-record entity resolution."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class CompanyEntity:
    company_id: str
    canonical_name: str
    legal_names: tuple[str, ...]
    brands: tuple[str, ...]
    domains: tuple[str, ...]
    nhtsa_makes: tuple[str, ...]
    industry: str = "Company"

    @property
    def entity_ref(self) -> str:
        return f"us-manufacturer:{self.company_id}"


def load_automotive_graph(path: str | Path) -> list[CompanyEntity]:
    payload = json.loads(Path(path).read_text())
    return [
        CompanyEntity(
            company_id=str(item["id"]),
            canonical_name=str(item["canonicalName"]),
            legal_names=tuple(str(value) for value in item.get("legalNames", [])),
            brands=tuple(str(value) for value in item.get("brands", [])),
            domains=tuple(str(value).lower() for value in item.get("domains", [])),
            nhtsa_makes=tuple(
                str(value).casefold() for value in item.get("nhtsaMakes", [])
            ),
            industry=str(item.get("industry") or ("Automotive" if item.get("nhtsaMakes") else "Company")),
        )
        for item in payload.get("companies", [])
    ]


def resolve_name(value: str, graph: list[CompanyEntity]) -> CompanyEntity | None:
    normalized = _normalize(value)
    if not normalized:
        return None
    for company in graph:
        candidates = company.legal_names + company.brands + company.nhtsa_makes
        if any(normalized == _normalize(candidate) for candidate in candidates):
            return company
    for company in graph:
        # A known name inside a longer name only counts when the rest is company
        # wording ("Lincoln Motor Company"), not another organisation ("MIT Lincoln
        # Laboratory"). The same rule applies to every company, preset or added.
        for candidate in company.legal_names + company.brands + company.nhtsa_makes:
            known = _normalize(candidate)
            match = re.search(rf"\b{re.escape(known)}\b", normalized) if len(known) >= 5 else None
            if match and set((normalized[: match.start()] + " " + normalized[match.end() :]).split()) <= COMPANY_WORDS:
                return company
    return None


# Words that may surround a brand in a legal name without making it another organisation.
COMPANY_WORDS = frozenset({
    "the", "of", "and", "co", "company", "corp", "corporation", "inc", "incorporated", "llc", "ltd", "limited",
    "plc", "ag", "gmbh", "sa", "nv", "group", "holdings", "motor", "motors", "automotive", "auto", "vehicles",
    "cars", "division", "north", "america", "american", "usa", "us", "international", "global",
})


# Sources whose records are linked to a company by the name they print.
NAME_MATCHED_SOURCES = frozenset({"us_nhtsa_vpic", "us_fcc_experimental"})


def matches_company(event: Mapping[str, Any], graph: list[CompanyEntity]) -> bool:
    """Re-check stored name matches with today's rules.

    Records saved by older collectors may have matched on part of a name (an
    NHTSA make lookup returns "STANFORD CUSTOMS" for "FORD"; "Lincoln" appeared
    in "MIT Lincoln Laboratory"). Those records are hidden from reports.
    """
    by_ref = {company.entity_ref: company for company in graph}
    for entity in event.get("entities") or []:
        company = by_ref.get(str(entity.get("entity_ref") or ""))
        name = str(entity.get("observed_name") or "")
        if company is None or not name:
            continue
        if event.get("sourceId") not in NAME_MATCHED_SOURCES or name.casefold() in company.nhtsa_makes:
            continue
        if resolve_name(name, graph) is not company:
            return False
    return True


def resolve_domain(hostname: str, graph: list[CompanyEntity]) -> CompanyEntity | None:
    host = hostname.casefold().strip().rstrip(".")
    for company in graph:
        if any(
            host == domain or host.endswith("." + domain) for domain in company.domains
        ):
            return company
    return None


def _normalize(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).split())
