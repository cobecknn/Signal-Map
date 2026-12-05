"""Move the existing supporting collectors into the public event path."""

from __future__ import annotations

import json

from .evidence import EntityLink, ObservedClaim, PublicEvent
from .models import RawObservation
from .store import EvidenceStore, StoredEvent


def observation_to_event(
    observation: RawObservation,
    *,
    company_name: str,
    entity_ref: str,
    raw_hash: str,
    fetched_at: str,
) -> PublicEvent:
    if observation.source == "rdap":
        source_id = "global_domain_rdap"
        group = "internet_domain"
        method = "unresolved_name"
        confidence = 0.3
    elif observation.source in {"github", "jobs"}:
        source_id = "global_voluntary_company_activity"
        group = "company_voluntary"
        method = "known_alias"
        confidence = 0.7
    else:
        raise ValueError(f"no public event bridge for {observation.source}")

    event_type = str(
        observation.payload.get("eventType") or "supporting_record_observed"
    )
    title = _title(observation)
    return PublicEvent(
        source_id=source_id,
        source_record_id=observation.obs_id,
        source_record_url=observation.source_url,
        source_first_seen_at=observation.first_seen,
        official_published_at=observation.observed_at,
        event_type=event_type,
        time_class="simultaneous_or_unknown",
        obligation_class=(
            "automatic_operational_trace"
            if observation.source == "rdap"
            else "voluntary_disclosure"
        ),
        title=title,
        summary=title,
        raw_content_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version="supporting-bridge-v1",
        entities=(
            EntityLink(
                observed_name=company_name,
                role="company",
                entity_ref=entity_ref,
                match_method=method,
                match_confidence=confidence,
                evidence=(observation.profile_id,),
            ),
        ),
        observed_claims=(ObservedClaim(title, tuple(observation.payload.keys())),),
        captured_fields=dict(observation.payload),
        locations=_locations(observation),
        topics=_topics(observation),
        independence_group=group,
    )


def store_observation(
    store: EvidenceStore,
    observation: RawObservation,
    *,
    company_name: str,
    entity_ref: str,
    fetched_at: str,
) -> StoredEvent:
    raw = json.dumps(
        observation.to_dict(), sort_keys=True, separators=(",", ":")
    ).encode()
    source_id = (
        "global_domain_rdap"
        if observation.source == "rdap"
        else "global_voluntary_company_activity"
    )
    raw_hash = store.put_raw(
        source_id=source_id,
        source_record_id=observation.obs_id,
        content=raw,
        fetched_at=fetched_at,
    )
    event = observation_to_event(
        observation,
        company_name=company_name,
        entity_ref=entity_ref,
        raw_hash=raw_hash,
        fetched_at=fetched_at,
    )
    return store.put_event(event)


def _title(observation: RawObservation) -> str:
    payload = observation.payload
    if observation.source == "github":
        return f"GitHub recorded {payload.get('eventType')} for {payload.get('repository')}"
    if observation.source == "jobs":
        event_type = payload.get("eventType")
        if event_type == "job_posting_removed":
            return f"A public job board no longer lists {payload.get('title')}"
        if event_type == "job_posting_changed":
            return f"A public job board changed the listing for {payload.get('title')}"
        return f"A public job board listed {payload.get('title')}"
    return f"RDAP recorded the domain {payload.get('domain')}"


def _locations(observation: RawObservation) -> tuple[str, ...]:
    location = observation.payload.get("location")
    return (str(location),) if location else ()


def _topics(observation: RawObservation) -> tuple[str, ...]:
    payload = observation.payload
    values = [str(value) for value in payload.get("topics") or []]
    values.extend(str(value) for value in payload.get("departments") or [])
    if payload.get("title"):
        values.extend(
            word.casefold() for word in str(payload["title"]).split() if len(word) >= 4
        )
    return tuple(dict.fromkeys(values))
