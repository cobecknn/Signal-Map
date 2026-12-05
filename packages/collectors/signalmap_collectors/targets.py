"""Monitored company settings for scheduled collection."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CareersTarget:
    provider: str
    site: str


@dataclass(frozen=True, slots=True)
class CompanyTarget:
    profile_id: str
    legal_name: str
    entity_ref: str
    aliases: tuple[str, ...]
    domains: tuple[str, ...]
    github_orgs: tuple[str, ...]
    careers: tuple[CareersTarget, ...]
    rdap_domains: tuple[str, ...]
    companies_house_name: str | None = None
    sec_cik: str | None = None


def load_targets(path: str | Path) -> list[CompanyTarget]:
    data = json.loads(Path(path).read_text())
    targets = []
    seen_profiles: set[str] = set()
    for item in data.get("companies") or []:
        profile_id = str(item["profileId"])
        if profile_id in seen_profiles:
            raise ValueError(f"profile ID is repeated: {profile_id}")
        seen_profiles.add(profile_id)
        careers = tuple(
            CareersTarget(provider=str(value["provider"]), site=str(value["site"]))
            for value in item.get("careers") or []
        )
        if any(value.provider not in {"greenhouse", "lever"} for value in careers):
            raise ValueError("career provider must be Greenhouse or Lever")
        target = CompanyTarget(
            profile_id=profile_id,
            legal_name=str(item["legalName"]),
            entity_ref=str(item["entityRef"]),
            aliases=tuple(str(value) for value in item.get("aliases") or []),
            domains=tuple(_domain(value) for value in item.get("domains") or []),
            github_orgs=tuple(str(value) for value in item.get("githubOrgs") or []),
            careers=careers,
            rdap_domains=tuple(
                _domain(value) for value in item.get("rdapDomains") or []
            ),
            companies_house_name=item.get("companiesHouseName"),
            sec_cik=item.get("secCik"),
        )
        if not target.legal_name.strip() or not target.entity_ref.strip():
            raise ValueError("company legal name and entity reference are required")
        targets.append(target)
    return targets


def _domain(value: object) -> str:
    domain = str(value).strip().lower().rstrip(".")
    if not domain or "/" in domain or ":" in domain:
        raise ValueError(f"invalid domain: {value}")
    return domain
