"""Build a plain evidence timeline from stored public events."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .evidence_correlation import correlate_public_events
from .models import parse_timestamp

DISCLAIMER = (
    "This timeline shows public records and careful links between them. "
    "It does not confirm a product, launch date, legal outcome, or investment result."
)


def build_timeline(
    events: Sequence[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    entity_ref: str,
    company_name: str,
    window_days: int = 30,
) -> dict[str, Any]:
    company_events = [event for event in events if _has_entity(event, entity_ref)]
    company_events.sort(
        key=lambda event: parse_timestamp(str(event["officialPublishedAt"]))
    )
    clusters = correlate_public_events(company_events, catalog, window_days=window_days)
    return {
        "entityRef": entity_ref,
        "companyName": company_name,
        "events": [
            {
                "eventId": event["eventId"],
                "date": event["officialPublishedAt"],
                "firstSeen": event["sourceFirstSeenAt"],
                "sourceId": event["sourceId"],
                "title": event["subject"]["title"],
                "topics": event["subject"]["topics"],
                "locations": event["subject"]["locations"],
                "observedClaims": event["evidence"]["observedClaims"],
                "sourceUrl": event["sourceRecordUrl"],
            }
            for event in company_events
        ],
        "clusters": [cluster.to_dict() for cluster in clusters],
        "disclaimer": DISCLAIMER,
    }


def _has_entity(event: Mapping[str, Any], entity_ref: str) -> bool:
    return any(
        entity.get("entity_ref") == entity_ref for entity in event.get("entities", [])
    )
