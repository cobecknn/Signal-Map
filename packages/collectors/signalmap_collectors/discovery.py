"""Deterministic cross-company discovery ranking and baseline calculations."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import timedelta
from typing import Any

from .company_graph import CompanyEntity
from .coverage import deep_companies
from .evidence_correlation import correlate_public_events
from .models import parse_timestamp
from .noise import event_noise_decision

BATCHED_EVENT_TYPES = {
    "vehicle_model_information_observed",
    "certificate_issuance_observed",
}
SEMANTIC_STOPWORDS = {
    "company", "corporation", "federal", "government", "information", "lists",
    "published", "public", "record", "records", "system", "testing",
}


def rank_discoveries(
    events: Sequence[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    window_days: int = 30,
) -> list[dict[str, Any]]:
    by_entity: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for event in sorted(events, key=lambda item: str(item["eventId"])):
        if not event_noise_decision(event)["kept"]:
            continue
        for entity in event.get("entities", []):
            ref = str(entity.get("entity_ref") or "")
            if ref and not ref.startswith("unresolved:"):
                by_entity[ref].append(event)
    ranked: list[dict[str, Any]] = []
    for entity_ref, items in by_entity.items():
        latest = max(
            parse_timestamp(str(item["officialPublishedAt"])) for item in items
        )
        recent_start = latest - timedelta(days=window_days)
        recent_records = [
            item
            for item in items
            if parse_timestamp(str(item["officialPublishedAt"])) >= recent_start
        ]
        if not recent_records:
            continue
        recent = _meaningful_changes(recent_records)
        baseline_records = [
            item
            for item in items
            if parse_timestamp(str(item["officialPublishedAt"])) < recent_start
        ]
        baseline = _meaningful_changes(baseline_records)
        first_observed = min(
            parse_timestamp(str(item.get("sourceFirstSeenAt") or item["officialPublishedAt"]))
            for item in items
        )
        last_observed = max(
            parse_timestamp(str(item.get("sourceFirstSeenAt") or item["officialPublishedAt"]))
            for item in items
        )
        coverage_days = max(0, (last_observed - first_observed).days)
        baseline_ready = coverage_days >= 90
        baseline_months = max(1, min(6, coverage_days // 30))
        baseline_per_month = len(baseline) / baseline_months if baseline_ready else 0.0
        source_groups = {
            str(item.get("provenance", {}).get("independenceGroup") or "unknown")
            for item in recent_records
        }
        representatives = _representative_events(recent_records)
        clusters = correlate_public_events(representatives, catalog, window_days=window_days)
        cluster = clusters[0] if clusters else None
        # A single source can be useful evidence, but it is not enough to put a
        # company in the customer investigation queue. This prevents routine
        # sector feeds (for example, vehicle model lists) from becoming signals.
        if len(source_groups) < 2:
            continue
        dimensions = _signal_dimensions(
            representatives,
            baseline_ready=baseline_ready,
            recent_changes=len(recent),
            baseline_per_month=baseline_per_month,
        )
        rank_score = dimensions["overall"]
        history = _history(items, latest)
        ranked.append(
            {
                "entityRef": entity_ref,
                "latestEventAt": latest.isoformat().replace("+00:00", "Z"),
                "recentEvents": len(recent),
                "baselineEventsPerMonth": round(baseline_per_month, 1),
                "sourceFamilies": sorted(source_groups),
                "independentSources": len(source_groups),
                "hasCrossSourceCluster": bool(cluster),
                "rankScore": round(rank_score, 2),
                "signalStrength": dimensions,
                "baselineReady": baseline_ready,
                "coverageDays": coverage_days,
                "history": history,
                "reasons": _reasons(recent, baseline_per_month, source_groups, cluster, baseline_ready),
                "eventIds": [str(item["eventId"]) for item in recent_records],
                "representativeEventIds": [str(item["eventId"]) for item in representatives],
            }
        )
    return sorted(ranked, key=lambda item: (-item["rankScore"], item["entityRef"]))


def _reasons(recent, baseline, groups, cluster, baseline_ready) -> list[str]:
    reasons = [f"{len(recent)} changes found in the current review period"]
    if baseline_ready:
        reasons.append(f"Usually {baseline:.1f} changes a month in the history collected so far")
    else:
        reasons.append("Not enough history collected yet for a fair comparison")
    if len(groups) > 1:
        reasons.append(f"Found in {len(groups)} different public sources")
    if cluster:
        reasons.append("Records from different sources appeared within 30 days")
    return reasons


def _meaningful_changes(events: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    grouped: dict[str, Mapping[str, Any]] = {}
    for event in events:
        event_type = str(event.get("eventType") or "record")
        if event_type in BATCHED_EVENT_TYPES:
            date = parse_timestamp(str(event["officialPublishedAt"])).date().isoformat()
            key = f"{event['sourceId']}:{event_type}:{date}"
        else:
            key = str(event["eventId"])
        grouped.setdefault(key, event)
    return list(grouped.values())


def _representative_events(events: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    by_source: dict[str, Mapping[str, Any]] = {}
    for event in events:
        group = str(event.get("provenance", {}).get("independenceGroup") or event["sourceId"])
        previous = by_source.get(group)
        if previous is None or parse_timestamp(str(event["officialPublishedAt"])) > parse_timestamp(str(previous["officialPublishedAt"])):
            by_source[group] = event
    return list(by_source.values())


def _signal_dimensions(
    events: Sequence[Mapping[str, Any]], *, baseline_ready: bool,
    recent_changes: int, baseline_per_month: float,
) -> dict[str, Any]:
    dates = [parse_timestamp(str(event["officialPublishedAt"])) for event in events]
    span_days = max(0, (max(dates) - min(dates)).days)
    temporal = 100 if span_days <= 7 else 80 if span_days <= 14 else 60
    groups = {str(event.get("provenance", {}).get("independenceGroup") or event["sourceId"]) for event in events}
    independence = min(100, len(groups) * 35)
    if baseline_ready:
        lift = recent_changes / max(1.0, baseline_per_month)
        historical = min(100, round(lift * 25))
        historical_label = "More activity than usual"
    else:
        historical = None
        historical_label = "Not enough history collected yet"
    semantic = _semantic_relatedness(events)
    overall = round(
        temporal * 0.25 + independence * 0.30
        + (historical if historical is not None else 25) * 0.20 + semantic * 0.25
    )
    return {
        "overall": overall,
        "label": "Weak" if overall < 45 else "Medium" if overall < 70 else "Strong",
        "dimensions": [
            {"id": "timing", "label": "How close together", "score": temporal, "detail": "Key records appeared on the same day" if span_days == 0 else f"Key records appeared {span_days} days apart"},
            {"id": "sources", "label": "Different sources", "score": independence, "detail": f"Found in {len(groups)} different public sources"},
            {"id": "history", "label": "Compared with past activity", "score": historical, "detail": historical_label},
            {"id": "subject", "label": "Same subject", "score": semantic, "detail": "The records cover similar subjects" if semantic >= 35 else "The records cover different subjects"},
        ],
    }


def _semantic_relatedness(events: Sequence[Mapping[str, Any]]) -> int:
    entity_tokens = {
        token
        for event in events
        for entity in event.get("entities", [])
        for token in re.findall(r"[a-z0-9]+", str(entity.get("observed_name") or "").casefold())
        if len(token) >= 3
    }
    by_source: list[set[str]] = []
    for event in events:
        subject = event.get("subject", {})
        values = [*subject.get("topics", []), subject.get("title", ""), subject.get("summary", "")]
        tokens = {
            token for value in values
            for token in re.findall(r"[a-z0-9]+", str(value).casefold())
            if len(token) >= 5 and token not in SEMANTIC_STOPWORDS and token not in entity_tokens
        }
        by_source.append(tokens)
    shared = set().union(*(left & right for index, left in enumerate(by_source) for right in by_source[index + 1:]))
    return 10 if not shared else 35 if len(shared) == 1 else 60 if len(shared) == 2 else 80


def _history(events: Sequence[Mapping[str, Any]], latest) -> list[dict[str, Any]]:
    changes = _meaningful_changes(events)
    counts: dict[str, int] = defaultdict(int)
    for event in changes:
        counts[parse_timestamp(str(event["officialPublishedAt"])).strftime("%Y-%m")] += 1
    history = []
    for offset in range(5, -1, -1):
        point = latest - timedelta(days=offset * 30)
        key = point.strftime("%Y-%m")
        history.append({"period": point.strftime("%b"), "count": counts[key], "current": offset == 0})
    return history


def company_cards(
    graph: Sequence[CompanyEntity], rankings: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Build customer-visible cards only for companies with retained activity.

    The company graph is a collection aid, not a customer directory.  Returning
    every monitored entity made an empty watchlist look like a set of findings
    and needlessly exposed the shape of the internal search universe.
    """
    by_ref = {str(item["entityRef"]): item for item in rankings}
    deep = {item["id"] for item in deep_companies()}
    cards = []
    for company in graph:
        ranking = by_ref.get(company.entity_ref)
        if ranking is None:
            continue
        cards.append(
            {
                "id": company.company_id,
                "name": company.canonical_name,
                "industry": company.industry,
                "activityState": "Possible upcoming activity"
                if ranking["hasCrossSourceCluster"]
                else "New public activity",
                "latestMeaningfulEvent": ranking["latestEventAt"],
                "activeSourceFamilies": ranking["independentSources"],
                "recentEvents": ranking["recentEvents"],
                "baselineEventsPerMonth": ranking["baselineEventsPerMonth"],
                "rankScore": ranking["rankScore"],
                "datasetLabel": "Public records",
                "coverageTier": "Deep coverage" if company.company_id in deep else "Broad scan",
                "lastCollectedAt": ranking["latestEventAt"],
            }
        )
    return sorted(cards, key=lambda item: (-item["rankScore"], item["name"]))
