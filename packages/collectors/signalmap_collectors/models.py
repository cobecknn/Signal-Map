"""Shared observation model for secondary collectors."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any

ALLOWED_SOURCES = {"ct", "nhtsa", "fcc", "github", "jobs", "rdap", "dns"}


def parse_timestamp(value: str | None, *, field: str = "timestamp") -> datetime:
    if not value:
        raise ValueError(f"{field} is required")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_timestamp(value: str, *, field: str = "timestamp") -> str:
    return parse_timestamp(value, field=field).isoformat().replace("+00:00", "Z")


def observation_id(source: str, profile_id: str, source_record_id: str) -> str:
    material = f"{source}\0{profile_id}\0{source_record_id}".encode()
    return f"obs_{sha256(material).hexdigest()[:24]}"


@dataclass(frozen=True, slots=True)
class RawObservation:
    """A source record normalized to the draft slice 1/5 contract."""

    obs_id: str
    profile_id: str
    source: str
    observed_at: str
    first_seen: str
    payload: Mapping[str, Any]
    source_url: str
    raw_record_ref: str

    def __post_init__(self) -> None:
        if self.source not in ALLOWED_SOURCES:
            raise ValueError(f"unsupported source: {self.source}")
        if not self.profile_id.strip():
            raise ValueError("profile_id is required")
        if not self.source_url.startswith("https://"):
            raise ValueError("source_url must be an HTTPS URL")
        parse_timestamp(self.observed_at, field="observed_at")
        parse_timestamp(self.first_seen, field="first_seen")

    def to_dict(self) -> dict[str, Any]:
        return {
            "obsId": self.obs_id,
            "profileId": self.profile_id,
            "source": self.source,
            "observedAt": self.observed_at,
            "firstSeen": self.first_seen,
            "payload": dict(self.payload),
            "sourceUrl": self.source_url,
            "rawRecordRef": self.raw_record_ref,
        }
