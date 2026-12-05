"""Load and check the public source catalog without extra dependencies."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCORE_FIELDS = (
    "compulsion",
    "preactivity",
    "breadth",
    "publicAccess",
    "entitySpecificity",
    "signalRichness",
    "timeliness",
)
PREACTIVITY_CLASSES = {"precondition", "advance_notice", "predecision", "preexecution"}
VOLUNTARY_CLASSES = {"voluntary_legal_protection", "voluntary_disclosure"}


@dataclass(frozen=True, slots=True)
class CatalogProblem:
    source_id: str
    message: str


def load_catalog(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise TypeError("source catalog must be a JSON object")
    return data


def validate_catalog(catalog: dict[str, Any]) -> list[CatalogProblem]:
    problems: list[CatalogProblem] = []
    sources = catalog.get("sources")
    if not isinstance(sources, list):
        return [CatalogProblem("catalog", "sources must be a list")]

    seen_ids: set[str] = set()
    seen_families: set[str] = set()
    for source in sources:
        if not isinstance(source, dict):
            problems.append(CatalogProblem("unknown", "source must be an object"))
            continue
        source_id = str(source.get("id") or "missing_id")
        if source_id in seen_ids:
            problems.append(CatalogProblem(source_id, "source ID is repeated"))
        seen_ids.add(source_id)
        seen_families.add(str(source.get("family") or ""))

        score = source.get("score") or {}
        expected_total = sum(int(score.get(field, -100)) for field in SCORE_FIELDS)
        if score.get("total") != expected_total:
            problems.append(
                CatalogProblem(source_id, "score total does not match its parts")
            )

        tier = source.get("tier")
        obligation = source.get("obligationClass")
        time_class = source.get("timeClass")
        eligible = source.get("preactivityEligible")
        access = source.get("access") or {}
        evidence = source.get("evidence") or {}

        expected_eligibility = (
            time_class in PREACTIVITY_CLASSES
            and tier in {"A", "B"}
            and source.get("status") in {"researched", "verified"}
        )
        if eligible is not expected_eligibility:
            problems.append(
                CatalogProblem(
                    source_id, "preactivity setting does not match time and tier"
                )
            )
        if obligation in VOLUNTARY_CLASSES and tier == "A":
            problems.append(
                CatalogProblem(source_id, "a voluntary source cannot be Tier A")
            )
        if tier == "A" and (
            expected_total < 15
            or score.get("compulsion", 0) < 2
            or score.get("preactivity", 0) < 2
            or score.get("breadth", 0) < 2
        ):
            problems.append(
                CatalogProblem(source_id, "Tier A score does not pass the gate")
            )
        if tier in {"A", "B"} and source.get("status") in {"researched", "verified"}:
            if not evidence.get("obligationUrls") or not evidence.get("accessUrls"):
                problems.append(
                    CatalogProblem(
                        source_id, "Tier A and B sources need official evidence links"
                    )
                )
            if not access.get("public"):
                problems.append(
                    CatalogProblem(source_id, "Tier A and B sources must be public")
                )
        if source.get("status") == "rejected" and (
            not source.get("hardFailure") or not source.get("reconsiderWhen")
        ):
            problems.append(
                CatalogProblem(
                    source_id, "rejected sources need a reason and review condition"
                )
            )
        if obligation == "confidential_mandatory" and (
            source.get("status") != "rejected" or tier != "D" or eligible
        ):
            problems.append(
                CatalogProblem(source_id, "confidential records must be rejected")
            )
        if time_class in {"post_event", "confidential"} and eligible:
            problems.append(
                CatalogProblem(
                    source_id, "late or confidential records cannot be early"
                )
            )
        if source.get("absenceMeaning") is None:
            problems.append(CatalogProblem(source_id, "absence meaning is required"))

    if len(seen_families) < 30:
        problems.append(
            CatalogProblem("catalog", "all 30 broad source families are required")
        )
    return problems


def require_valid_catalog(path: str | Path) -> dict[str, Any]:
    catalog = load_catalog(path)
    problems = validate_catalog(catalog)
    if problems:
        detail = "; ".join(
            f"{problem.source_id}: {problem.message}" for problem in problems
        )
        raise ValueError(detail)
    return catalog


def catalog_markdown(catalog: dict[str, Any]) -> str:
    """Return the short catalog table used by contributors and board reviews."""
    lines = [
        "# Public source list",
        "",
        "This list says what each source can tell us and whether it belongs in early activity checks.",
        "GitHub, jobs and domain data are still useful, but weak clues cannot prove a company plan.",
        "",
        "| Source | Family | Place | Tier | Early use | State |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    ordered = sorted(
        catalog["sources"], key=lambda item: (item["tier"], item["family"], item["id"])
    )
    for source in ordered:
        early_use = "yes" if source["preactivityEligible"] else "no"
        lines.append(
            f"| {source['name']} | `{source['family']}` | {source['jurisdiction']} | "
            f"{source['tier']} | {early_use} | {source['status']} |"
        )
    lines.extend(
        [
            "",
            "## How to read the tiers",
            "",
            "* Tier A records are the strongest public records for a covered activity.",
            "* Tier B records are useful but have a clear gap, delay, or coverage limit.",
            "* Tier C records are background information and do not drive early alerts.",
            "* Tier D records are rejected as main evidence. Some can still support a lead.",
            "",
            "Missing data is not treated as proof unless a source has complete coverage for the exact activity, place and time.",
            "",
        ]
    )
    return "\n".join(lines)
