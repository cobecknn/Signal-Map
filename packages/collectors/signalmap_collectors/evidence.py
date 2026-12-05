"""Shared public record format used by broad source collectors."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from .models import normalize_timestamp

ENTITY_ROLES = {
    "applicant",
    "authority",
    "buyer",
    "supplier",
    "target",
    "acquirer",
    "issuer",
    "employer",
    "registrant",
    "company",
}
MATCH_METHODS = {
    "stable_identifier",
    "exact_name_and_place",
    "known_alias",
    "domain_link",
    "unresolved_name",
}


def content_hash(content: bytes) -> str:
    return f"sha256:{sha256(content).hexdigest()}"


def event_id(source_id: str, source_record_id: str) -> str:
    digest = sha256(f"{source_id}\0{source_record_id}".encode()).hexdigest()[:24]
    return f"event_{digest}"


@dataclass(frozen=True, slots=True)
class EntityLink:
    observed_name: str
    role: str
    entity_ref: str
    match_method: str = "unresolved_name"
    match_confidence: float = 0.0
    stable_id: str | None = None
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.role not in ENTITY_ROLES:
            raise ValueError(f"unsupported entity role: {self.role}")
        if self.match_method not in MATCH_METHODS:
            raise ValueError(f"unsupported match method: {self.match_method}")
        if not 0 <= self.match_confidence <= 1:
            raise ValueError("match confidence must be between zero and one")
        if self.match_method == "stable_identifier" and not self.stable_id:
            raise ValueError("stable identifier matching needs a stable ID")


@dataclass(frozen=True, slots=True)
class ObservedClaim:
    text: str
    source_fields: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class InferredClaim:
    text: str
    reason: str
    uncertainty: str
    alternatives: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PublicEvent:
    source_id: str
    source_record_id: str
    source_record_url: str
    source_first_seen_at: str
    official_published_at: str
    event_type: str
    time_class: str
    obligation_class: str
    title: str
    summary: str
    raw_content_hash: str
    fetched_at: str
    parser_version: str
    entities: tuple[EntityLink, ...]
    observed_claims: tuple[ObservedClaim, ...]
    captured_fields: Mapping[str, Any]
    official_updated_at: str | None = None
    planned_or_effective_at: str | None = None
    locations: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    inferred_claims: tuple[InferredClaim, ...] = ()
    source_terms_version: str | None = None
    independence_group: str = "unknown"
    event_id: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "event_id", event_id(self.source_id, self.source_record_id)
        )
        if not self.source_record_url.startswith("https://"):
            raise ValueError("source record URL must use HTTPS")
        if not self.raw_content_hash.startswith("sha256:"):
            raise ValueError("raw content hash must use SHA-256")
        for field_name in (
            "source_first_seen_at",
            "official_published_at",
            "fetched_at",
        ):
            object.__setattr__(
                self, field_name, normalize_timestamp(getattr(self, field_name))
            )
        for field_name in ("official_updated_at", "planned_or_effective_at"):
            value = getattr(self, field_name)
            if value:
                object.__setattr__(self, field_name, normalize_timestamp(value))
        if not self.observed_claims:
            raise ValueError("a public event needs at least one observed claim")

    def to_dict(self) -> dict[str, Any]:
        return {
            "eventId": self.event_id,
            "sourceId": self.source_id,
            "sourceRecordId": self.source_record_id,
            "sourceRecordUrl": self.source_record_url,
            "sourceFirstSeenAt": self.source_first_seen_at,
            "officialPublishedAt": self.official_published_at,
            "officialUpdatedAt": self.official_updated_at,
            "plannedOrEffectiveAt": self.planned_or_effective_at,
            "eventType": self.event_type,
            "timeClass": self.time_class,
            "obligationClass": self.obligation_class,
            "entities": [asdict(entity) for entity in self.entities],
            "subject": {
                "title": self.title,
                "summary": self.summary,
                "locations": list(self.locations),
                "topics": list(self.topics),
            },
            "evidence": {
                "rawContentHash": self.raw_content_hash,
                "capturedFields": dict(self.captured_fields),
                "observedClaims": [asdict(claim) for claim in self.observed_claims],
                "inferredClaims": [asdict(claim) for claim in self.inferred_claims],
            },
            "provenance": {
                "fetchedAt": self.fetched_at,
                "parserVersion": self.parser_version,
                "sourceTermsVersion": self.source_terms_version,
                "independenceGroup": self.independence_group,
            },
        }
