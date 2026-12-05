"""Join public events only when company IDs, time and source independence agree."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from typing import Any

from .models import parse_timestamp


@dataclass(frozen=True, slots=True)
class EvidenceCluster:
    cluster_id: str
    entity_ref: str
    event_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    independence_groups: tuple[str, ...]
    window_start: str
    window_end: str
    strength: str
    explanation: str
    citations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "clusterId": self.cluster_id,
            "entityRef": self.entity_ref,
            "eventIds": list(self.event_ids),
            "sourceIds": list(self.source_ids),
            "windowStart": self.window_start,
            "windowEnd": self.window_end,
            "strength": self.strength,
            "explanation": self.explanation,
            "citations": list(self.citations),
        }


def correlate_public_events(
    events: Iterable[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    window_days: int = 30,
) -> list[EvidenceCluster]:
    if window_days < 1:
        raise ValueError("window days must be positive")
    by_entity: dict[str, list[Mapping[str, Any]]] = {}
    for event in events:
        for entity in event.get("entities", []):
            entity_ref = str(entity.get("entity_ref") or "")
            if not entity_ref or entity_ref.startswith("unresolved:"):
                continue
            by_entity.setdefault(entity_ref, []).append(event)

    output: list[EvidenceCluster] = []
    window = timedelta(days=window_days)
    for entity_ref, entity_events in by_entity.items():
        unique = {str(event["eventId"]): event for event in entity_events}
        ordered = sorted(
            unique.values(),
            key=lambda event: parse_timestamp(event["officialPublishedAt"]),
        )
        group: list[Mapping[str, Any]] = []
        for event in ordered:
            if group and (
                parse_timestamp(str(event["officialPublishedAt"]))
                - parse_timestamp(str(group[0]["officialPublishedAt"]))
                > window
            ):
                cluster = _build_cluster(entity_ref, group, catalog, window_days)
                if cluster:
                    output.append(cluster)
                group = []
            group.append(event)
        cluster = _build_cluster(entity_ref, group, catalog, window_days)
        if cluster:
            output.append(cluster)
    return output


def _build_cluster(
    entity_ref: str,
    events: list[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
    window_days: int,
) -> EvidenceCluster | None:
    by_group: dict[str, Mapping[str, Any]] = {}
    for event in events:
        group = str(event.get("provenance", {}).get("independenceGroup") or "unknown")
        by_group.setdefault(group, event)
    if len(by_group) < 2:
        return None
    independent = list(by_group.values())
    tiers = [
        str(catalog.get(str(event["sourceId"]), {}).get("tier", "D"))
        for event in independent
    ]
    voluntary_only = all(
        str(event.get("provenance", {}).get("independenceGroup")) == "company_voluntary"
        for event in independent
    )
    tier_a_count = tiers.count("A")
    if tier_a_count >= 2:
        strength = "strong"
        reason = "two independent Tier A public sources"
    elif tier_a_count == 1 and any(tier == "B" for tier in tiers):
        strength = "medium"
        reason = "one Tier A source and one independent Tier B source"
    else:
        strength = "low"
        reason = "supporting or limited sources"
    if voluntary_only:
        strength = "low"
        reason = "voluntary company activity only"

    event_ids = tuple(str(event["eventId"]) for event in independent)
    digest = sha256(f"{entity_ref}\0{'|'.join(event_ids)}".encode()).hexdigest()[:20]
    return EvidenceCluster(
        cluster_id=f"cluster_{digest}",
        entity_ref=entity_ref,
        event_ids=event_ids,
        source_ids=tuple(str(event["sourceId"]) for event in independent),
        independence_groups=tuple(by_group),
        window_start=str(independent[0]["officialPublishedAt"]),
        window_end=str(independent[-1]["officialPublishedAt"]),
        strength=strength,
        explanation=(
            f"Records from {len(independent)} independent source groups appeared within "
            f"{window_days} days. This is {reason}. It is a lead, not proof of an unannounced plan."
        ),
        citations=tuple(str(event["sourceRecordUrl"]) for event in independent),
    )
