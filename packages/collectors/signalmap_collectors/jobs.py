"""Normalizers for public Greenhouse and Lever careers endpoints."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any
from urllib.parse import quote

from .http import JsonHttpClient
from .models import RawObservation, normalize_timestamp, observation_id


@dataclass(slots=True)
class JobBaseline:
    postings: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"postings": self.postings}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any] | None) -> JobBaseline:
        if not value:
            return cls()
        postings = value.get("postings") or {}
        if not isinstance(postings, Mapping):
            raise TypeError("saved job baseline is invalid")
        return cls(postings={str(key): dict(item) for key, item in postings.items()})


class CareersCollector:
    """Fetch supported public careers feeds; normalization remains provider-specific."""

    def __init__(self, http: JsonHttpClient | None = None) -> None:
        self.http = http or JsonHttpClient()

    def fetch_greenhouse(self, board_token: str) -> Mapping[str, Any]:
        token = quote(board_token, safe="")
        result = self.http.get_json(
            f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        )
        if not isinstance(result, Mapping):
            raise TypeError("Greenhouse response must be an object")
        return result

    def fetch_lever(self, site: str) -> list[Mapping[str, Any]]:
        site_name = quote(site, safe="")
        result = self.http.get_json(
            f"https://api.lever.co/v0/postings/{site_name}?mode=json"
        )
        if not isinstance(result, list):
            raise TypeError("Lever response must be a list")
        return result


def parse_greenhouse_jobs(
    *,
    profile_id: str,
    board_token: str,
    response: Mapping[str, Any],
    first_seen: str | None = None,
) -> list[RawObservation]:
    jobs = response.get("jobs")
    if not isinstance(jobs, list):
        raise TypeError("Greenhouse response must contain a jobs list")
    endpoint = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    return [
        _job_observation(
            profile_id=profile_id,
            provider="greenhouse",
            job_id=str(_required(job, "id")),
            title=str(_required(job, "title")),
            location=_greenhouse_location(job),
            departments=_greenhouse_departments(job),
            observed_at=str(_required(job, "updated_at")),
            first_seen=first_seen,
            source_url=str(job.get("absolute_url") or endpoint),
        )
        for job in jobs
    ]


def parse_lever_jobs(
    *,
    profile_id: str,
    site: str,
    response: Iterable[Mapping[str, Any]],
    first_seen: str | None = None,
) -> list[RawObservation]:
    observations: list[RawObservation] = []
    for job in response:
        categories = job.get("categories") or {}
        created_at = _lever_timestamp(_required(job, "createdAt"))
        observations.append(
            _job_observation(
                profile_id=profile_id,
                provider="lever",
                job_id=str(_required(job, "id")),
                title=str(_required(job, "text")),
                location=str(categories.get("location") or "Unspecified"),
                departments=[str(categories.get("team"))]
                if categories.get("team")
                else [],
                observed_at=created_at,
                first_seen=first_seen,
                source_url=str(
                    job.get("hostedUrl")
                    or f"https://api.lever.co/v0/postings/{site}/{job['id']}"
                ),
            )
        )
    return observations


def _job_observation(
    *,
    profile_id: str,
    provider: str,
    job_id: str,
    title: str,
    location: str,
    departments: list[str],
    observed_at: str,
    first_seen: str | None,
    source_url: str,
) -> RawObservation:
    normalized_time = normalize_timestamp(observed_at)
    return RawObservation(
        obs_id=observation_id("jobs", profile_id, f"{provider}:{job_id}"),
        profile_id=profile_id,
        source="jobs",
        observed_at=normalized_time,
        first_seen=normalize_timestamp(first_seen) if first_seen else normalized_time,
        payload={
            "eventType": "job_posting_observed",
            "provider": provider,
            "jobId": job_id,
            "title": title,
            "location": location,
            "departments": departments,
        },
        source_url=source_url,
        raw_record_ref=f"jobs:{provider}:{job_id}:{normalized_time}",
    )


def reconcile_job_observations(
    observations: Iterable[RawObservation],
    *,
    baseline: JobBaseline | None = None,
    detected_at: str,
) -> tuple[list[RawObservation], JobBaseline]:
    """Return new, changed, and removed postings against the saved board state."""

    previous = baseline or JobBaseline()
    current: dict[str, dict[str, Any]] = {}
    output: list[RawObservation] = []
    normalized_detected_at = normalize_timestamp(detected_at)
    for observation in observations:
        key = _job_key(observation.payload)
        snapshot = observation.to_dict()
        current[key] = snapshot
        old = previous.postings.get(key)
        if old is None:
            output.append(observation)
            continue
        if _job_meaningful_fields(old) != _job_meaningful_fields(snapshot):
            output.append(
                _job_change_observation(
                    observation,
                    event_type="job_posting_changed",
                    detected_at=normalized_detected_at,
                )
            )

    for key, old in previous.postings.items():
        if key not in current:
            output.append(_removed_job_observation(old, normalized_detected_at))
    return output, JobBaseline(current)


def _job_key(payload: Mapping[str, Any]) -> str:
    return f"{_required(payload, 'provider')}:{_required(payload, 'jobId')}"


def _job_meaningful_fields(observation: Mapping[str, Any]) -> tuple[Any, ...]:
    payload = observation.get("payload") or {}
    return (
        payload.get("title"),
        payload.get("location"),
        tuple(sorted(payload.get("departments") or [])),
    )


def _job_change_observation(
    observation: RawObservation, *, event_type: str, detected_at: str
) -> RawObservation:
    payload = {**observation.payload, "eventType": event_type}
    digest = sha256(
        repr(_job_meaningful_fields(observation.to_dict())).encode()
    ).hexdigest()[:16]
    provider = str(payload["provider"])
    job_id = str(payload["jobId"])
    return RawObservation(
        obs_id=observation_id(
            "jobs", observation.profile_id, f"{provider}:{job_id}:change:{digest}"
        ),
        profile_id=observation.profile_id,
        source="jobs",
        observed_at=observation.observed_at,
        first_seen=detected_at,
        payload=payload,
        source_url=observation.source_url,
        raw_record_ref=f"jobs:{provider}:{job_id}:change:{digest}",
    )


def _removed_job_observation(
    previous: Mapping[str, Any], detected_at: str
) -> RawObservation:
    payload = dict(previous.get("payload") or {})
    payload["eventType"] = "job_posting_removed"
    payload["removalDetectedAt"] = detected_at
    profile_id = str(previous["profileId"])
    provider = str(payload["provider"])
    job_id = str(payload["jobId"])
    source_url = str(previous["sourceUrl"])
    digest = sha256(repr(_job_meaningful_fields(previous)).encode()).hexdigest()[:16]
    return RawObservation(
        obs_id=observation_id(
            "jobs", profile_id, f"{provider}:{job_id}:removed:{digest}"
        ),
        profile_id=profile_id,
        source="jobs",
        observed_at=detected_at,
        first_seen=detected_at,
        payload=payload,
        source_url=source_url,
        raw_record_ref=f"jobs:{provider}:{job_id}:removed:{digest}",
    )


def _greenhouse_location(job: Mapping[str, Any]) -> str:
    location = job.get("location") or {}
    return str(location.get("name") or "Unspecified")


def _greenhouse_departments(job: Mapping[str, Any]) -> list[str]:
    departments = job.get("departments") or []
    return [str(item["name"]) for item in departments if item.get("name")]


def _lever_timestamp(value: Any) -> str:
    if isinstance(value, (int, float)):
        from datetime import datetime, timezone

        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat()
    return str(value)


def _required(record: Mapping[str, Any], key: str) -> Any:
    value = record.get(key)
    if value is None or value == "":
        raise ValueError(f"job record is missing {key}")
    return value
