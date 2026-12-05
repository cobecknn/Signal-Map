"""Create cautious explanations for already-selected public records."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


def interpret_cluster(events: Sequence[Mapping[str, Any]], *, baseline: Mapping[str, Any], reasons: Sequence[str]) -> dict[str, Any]:
    """Explain the selected records using fixed, evidence-bound rules."""
    del baseline
    return _rules_based_explanation(events, reasons)


def _rules_based_explanation(events: Sequence[Mapping[str, Any]], reasons: Sequence[str]) -> dict[str, Any]:
    by_token: dict[str, set[str]] = {}
    for event in events:
        tokens = {token for topic in event["subject"].get("topics", []) for token in re.findall(r"[a-z0-9]+", topic.casefold()) if len(token) > 4}
        for token in tokens:
            by_token.setdefault(token, set()).add(str(event["sourceId"]))
    shared = sorted(token for token, sources in by_token.items() if len(sources) >= 2)
    source_ids = {str(event["sourceId"]) for event in events}
    if {"us_fcc_experimental", "us_nhtsa_vpic", "global_certificate_transparency"} <= source_ids:
        hypothesis = "Possible connected-product testing and service preparation"
        reasoning = (
            "A wireless test authorisation, a vehicle-information change and new public web-certificate "
            "activity appeared close together. In combination, those records are consistent with technical "
            "testing and online-service preparation. They may still relate to separate projects or routine maintenance."
        )
        alternatives = [
            "Routine updates to an existing vehicle programme or connected service",
            "Separate technical changes that happened to occur in the same period",
        ]
    elif "us_fcc_experimental" in source_ids and "us_sec_proxy" in source_ids:
        hypothesis = "Wireless equipment testing alongside a company filing"
        reasoning = (
            "The FCC published an experimental authorisation for equipment testing and the SEC published a company filing "
            "within the same review period. The timing suggests they may belong to the same upcoming activity, but the records do not show that "
            "the filing and wireless test concern the same project."
        )
        alternatives = [
            "The wireless work is routine research unrelated to the SEC filing",
            "The two records concern separate business activities that happened close together",
        ]
    else:
        theme = shared[0].replace("_", " ") if shared else "operational change"
        claims = [
            str(claim.get("text", "")).rstrip(".")
            for event in events[:3]
            for claim in event.get("evidence", {}).get("observedClaims", [])[:1]
            if claim.get("text")
        ]
        hypothesis = f"Possible {theme} activity"
        evidence_summary = "; ".join(claims)
        reasoning = (
            f"The public records report that {evidence_summary}. " if evidence_summary else ""
        ) + (
            "The records concern the same company, appeared close together and came from different public sources. "
            "That combination may point to upcoming activity, but does not establish one project or business decision."
        )
        alternatives = [
            "Routine activity connected with existing operations",
            "Unrelated changes that happened to overlap in time",
        ]
    return {
        "mode": "rules",
        "primaryHypothesis": hypothesis,
        "reasoning": reasoning,
        "alternatives": alternatives,
        "uncertainty": "The records do not establish one programme or a confirmed announcement.",
        "evidenceIds": [str(event["eventId"]) for event in events],
    }
