"""Build a customer-facing investigation from retained public events."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .company_graph import CompanyEntity
from .discovery import rank_discoveries
from .evidence_correlation import correlate_public_events
from .interpretation import interpret_cluster
from .models import parse_timestamp
from .noise import event_noise_decision


def build_live_investigation(
    company: CompanyEntity,
    events: Sequence[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any] | None:
    company_events = [
        event for event in sorted(events, key=lambda item: str(item["eventId"]))
        if any(entity.get("entity_ref") == company.entity_ref for entity in event.get("entities", []))
    ]
    ranking = next(
        (item for item in rank_discoveries(company_events, catalog) if item["entityRef"] == company.entity_ref),
        None,
    )
    if ranking is None:
        return None

    ranked_ids = set(ranking["eventIds"])
    ranked_events = [event for event in company_events if event["eventId"] in ranked_ids]
    representative_ids = set(ranking["representativeEventIds"])
    selected = [event for event in ranked_events if event["eventId"] in representative_ids]
    selected.sort(key=lambda event: event["officialPublishedAt"])
    latest = max(parse_timestamp(event["officialPublishedAt"]) for event in ranked_events)
    presented = [_present_event(event, catalog) for event in selected]
    all_events = [_present_event(event, catalog, current=event["eventId"] in ranked_ids) for event in sorted(
        company_events, key=lambda event: event["officialPublishedAt"]
    )]
    noise_count = sum(not event_noise_decision(event)["kept"] for event in company_events)
    older_count = len(company_events) - noise_count - len(ranked_events)

    clusters = correlate_public_events(selected, catalog)
    reasons = ranking["reasons"]
    interpretation = interpret_cluster(presented, baseline={
        "typicalLabel": _typical_label(ranking),
        "currentLabel": f"{ranking['recentEvents']} recent changes",
    }, reasons=reasons)
    semantic_score = next(
        dimension["score"] for dimension in ranking["signalStrength"]["dimensions"]
        if dimension["id"] == "subject"
    )
    if semantic_score < 35:
        interpretation = _low_relatedness_interpretation(company, presented)
    source_ids = sorted({str(event["sourceId"]) for event in selected})
    return {
        "mode": "live",
        "datasetLabel": "Current public records",
        "datasetVersion": latest.date().isoformat(),
        "company": {
            "id": company.company_id,
            "name": company.canonical_name,
            "industry": company.industry,
        "monitoredPeriod": "Compared with its recent public records",
        },
        "headline": f"{company.canonical_name}: possible upcoming activity",
        "summary": f"Different public sources recorded changes involving {company.canonical_name} around the same time. They may be unrelated, so SignalMap has not treated them as one project.",
        "signalStrength": ranking["signalStrength"],
        "baseline": {
            "history": ranking["history"],
            "typicalLabel": _typical_label(ranking),
            "currentLabel": f"{ranking['recentEvents']} recent changes",
            "historicalAverage": ranking["baselineEventsPerMonth"],
            "explanation": "Routine rows from the same update count as one change. SignalMap waits until it has collected 90 days of records before comparing current activity with the past.",
            "version": "company-history",
        },
        "events": presented,
        "allEvents": all_events,
        "correlation": {
            **(clusters[0].to_dict() if clusters else {}),
            "version": "independent-public-sources",
            "windowDays": 30,
            "sourceIds": source_ids,
            "reasons": reasons,
            "explanation": "The records name the same company and appeared within 30 days of one another.",
        },
        "interpretation": {
            "classification": "inferred",
            "title": interpretation["primaryHypothesis"],
            "label": "Possible explanation",
            "summary": interpretation["reasoning"],
            "notClaimed": interpretation.get("notClaimed") or [interpretation["uncertainty"]],
            "reasoningMode": interpretation["mode"],
            "evidenceIds": interpretation["evidenceIds"],
            "alternatives": interpretation.get("alternatives", []),
        },
        "filtering": {
            "checked": len(company_events), "filtered": len(company_events) - len(selected),
            "retained": len(selected), "buckets": [{
                "reason": "Additional records from the same sources",
                "count": len(ranked_events) - len(selected),
            }, {
                "reason": "Routine certificate records excluded from signals",
                "count": noise_count,
            }, {
                "reason": "Records outside the current review period",
                "count": older_count,
            }], "version": "ct-noise-v2-and-source-grouping",
        },
        "collection": {
            "mode": "live", "checked": len(company_events),
            "sources": [{
                "sourceId": source_id,
                "recordsChecked": sum(event["sourceId"] == source_id for event in company_events),
                "collectedAt": max(event["provenance"]["fetchedAt"] for event in company_events if event["sourceId"] == source_id),
                "endpoint": "See each original public record",
            } for source_id in sorted({str(event["sourceId"]) for event in company_events})],
        },
        "disclaimer": "These findings come from public records. SignalMap grouped the records and listed possible explanations, but the company has not confirmed them.",
    }


def _present_event(
    event: Mapping[str, Any], catalog: Mapping[str, Mapping[str, Any]], *, current: bool = True
) -> dict[str, Any]:
    source = catalog.get(str(event["sourceId"]), {})
    noise = event_noise_decision(event)
    return {
        **event,
        "analysis": {
            "classification": "observed",
            "noiseFilter": noise,
            "retentionReasons": noise["filterReasons"] if not noise["kept"] else [
                "Matched to this company by a known name, number or web domain",
                "Appeared during the current review period" if current else "Saved as historical context outside the current review period",
                "Saved as part of this group of public records",
            ],
            "filterVersion": noise["filterVersion"],
            "baselineVersion": "grouped-company-history",
            "sourceLabel": _source_label(event, source),
            "technicalLabel": source.get("family") or "public record",
            "evidenceLabel": "Original public record",
            "collectionMode": "live",
        },
    }


def _typical_label(ranking: Mapping[str, Any]) -> str:
    if not ranking["baselineReady"]:
        return f"Not enough history yet ({ranking['coverageDays']} days collected)"
    return f"Usually {ranking['baselineEventsPerMonth']} changes a month"


def _low_relatedness_interpretation(
    company: CompanyEntity, events: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    summaries = [str(event["subject"]["summary"]).rstrip(".") for event in events]
    nhtsa = next((event for event in events if event["sourceId"] == "us_nhtsa_vpic"), None)
    not_claimed = [
        f"A new {company.canonical_name} programme",
        "That the records relate to the same project",
    ]
    if nhtsa:
        fields = nhtsa["evidence"]["capturedFields"]
        not_claimed.insert(1, f"A {fields.get('model year', '')} {fields.get('model', 'vehicle')} launch".strip())
    return {
        "mode": "rules",
        "primaryHypothesis": f"Separate {company.canonical_name} records appeared close together",
        "reasoning": (
            f"The public records report that {'; '.join(summaries)}. The records concern the same company "
            "and appeared close together, but they cover different subjects. There is no evidence yet that they are connected."
        ),
        "alternatives": [
            f"Routine updates to existing {company.canonical_name} operations or government datasets",
            f"Separate {company.canonical_name} activities that happened to occur around the same time",
            "A wider change, which would need more records about the same subject",
        ],
        "uncertainty": "The records do not establish one programme or project.",
        "notClaimed": not_claimed,
        "evidenceIds": [str(event["eventId"]) for event in events],
    }


def _source_label(event: Mapping[str, Any], source: Mapping[str, Any]) -> str:
    form = str(event.get("evidence", {}).get("capturedFields", {}).get("form") or "")
    if form == "8-K":
        return "SEC Form 8-K company filing"
    if form == "S-1":
        return "SEC securities registration filing"
    return str(source.get("name") or event["sourceId"])
