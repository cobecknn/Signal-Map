"""Configured companies plus any company a user asks about.

Companies a user adds are saved next to the evidence database and merged
with the configured universe into one graph file, so the existing
collectors, discovery and investigations treat them like any other company.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from packages.collectors.signalmap_collectors.company_graph import (
    CompanyEntity,
    load_automotive_graph,
)

DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


class CompanyRegistry:
    def __init__(self, universe_path: Path, custom_path: Path, merged_path: Path) -> None:
        self.universe_path = universe_path
        self.custom_path = custom_path
        self.merged_path = merged_path
        self._write_merged()

    def graph(self) -> list[CompanyEntity]:
        return load_automotive_graph(self.merged_path)

    def get(self, company_id: str) -> CompanyEntity | None:
        return next((company for company in self.graph() if company.company_id == company_id), None)

    def find(self, name: str) -> CompanyEntity | None:
        wanted = _key(name)
        for company in self.graph():
            names = {company.company_id, company.canonical_name, *company.legal_names, *company.brands}
            if wanted in {_key(value) for value in names}:
                return company
        return None

    def add(self, name: str, domains: list[str], industry: str = "") -> tuple[CompanyEntity, bool]:
        """Return the matching company, creating it when it is new."""
        name = " ".join(name.split())
        if not re.search(r"[A-Za-z0-9]", name):
            raise ValueError("Enter a company name")
        clean = [normalise_domain(domain) for domain in domains if domain.strip()]
        existing = self.find(name)
        if existing is not None:
            return existing, False
        company_id = _unique_id(slug(name), {company.company_id for company in self.graph()})
        custom = self._custom()
        custom["companies"].append({
            "id": company_id,
            "canonicalName": name,
            "industry": industry.strip() or "Company",
            "legalNames": [name],
            "brands": [name],
            "domains": clean,
            "nhtsaMakes": [],
            "addedByUser": True,
        })
        self.custom_path.parent.mkdir(parents=True, exist_ok=True)
        self.custom_path.write_text(json.dumps(custom, indent=2))
        self._write_merged()
        created = self.get(company_id)
        assert created is not None
        return created, True

    def _custom(self) -> dict[str, Any]:
        if not self.custom_path.exists():
            return {"version": 1, "companies": []}
        return json.loads(self.custom_path.read_text())

    def _write_merged(self) -> None:
        universe = json.loads(self.universe_path.read_text())
        known = {item["id"] for item in universe["companies"]}
        extra = [item for item in self._custom()["companies"] if item["id"] not in known]
        merged = {**universe, "companies": [*universe["companies"], *extra]}
        self.merged_path.parent.mkdir(parents=True, exist_ok=True)
        self.merged_path.write_text(json.dumps(merged, indent=2))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:60] or "company"


def normalise_domain(value: str) -> str:
    domain = re.sub(r"^[a-z]+://", "", value.strip().casefold()).split("/")[0].split(":")[0]
    domain = domain.removeprefix("www.")
    if not DOMAIN.match(domain):
        raise ValueError(f"'{value}' is not a website domain such as example.com")
    return domain


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _unique_id(base: str, taken: set[str]) -> str:
    candidate, number = base, 2
    while candidate in taken:
        candidate, number = f"{base}-{number}", number + 1
    return candidate
