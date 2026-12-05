"""Explainable time-window correlation for observations from distinct sources."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256

from .models import RawObservation, parse_timestamp


@dataclass(frozen=True, slots=True)
class SignalCluster:
    cluster_id: str
    profile_id: str
    window_start: str
    window_end: str
    sources: tuple[str, ...]
    observation_ids: tuple[str, ...]
    evidence_level: str
    strength: float
    matched_topics: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, object]:
        return {
            "clusterId": self.cluster_id,
            "profileId": self.profile_id,
            "windowStart": self.window_start,
            "windowEnd": self.window_end,
            "sources": list(self.sources),
            "observationIds": list(self.observation_ids),
            "evidenceLevel": self.evidence_level,
            "strength": self.strength,
            "matchedTopics": list(self.matched_topics),
            "explanation": self.explanation,
        }


def correlate_observations(
    observations: Iterable[RawObservation],
    *,
    window_days: int = 30,
    min_sources: int = 2,
) -> list[SignalCluster]:
    """Cluster nearby events, requiring independently named source families.

    Voluntary-only clusters are capped at low investigative strength. The function
    does not interpret missing events and does not turn correlation into a claim.
    """
    if window_days < 1:
        raise ValueError("window_days must be positive")
    if min_sources < 2:
        raise ValueError("min_sources must be at least two")

    by_profile: dict[str, list[RawObservation]] = {}
    for observation in observations:
        by_profile.setdefault(observation.profile_id, []).append(observation)

    clusters: list[SignalCluster] = []
    window = timedelta(days=window_days)
    for profile_id, items in by_profile.items():
        ordered = sorted(items, key=lambda item: parse_timestamp(item.observed_at))
        candidate: list[RawObservation] = []
        for current in ordered:
            if candidate and (
                parse_timestamp(current.observed_at)
                - parse_timestamp(candidate[0].observed_at)
                > window
            ):
                cluster = _make_cluster(profile_id, candidate, window_days, min_sources)
                if cluster:
                    clusters.append(cluster)
                candidate = []
            candidate.append(current)
        cluster = _make_cluster(profile_id, candidate, window_days, min_sources)
        if cluster:
            clusters.append(cluster)
    return clusters


def _make_cluster(
    profile_id: str,
    candidate: list[RawObservation],
    window_days: int,
    min_sources: int,
) -> SignalCluster | None:
    sources = tuple(sorted({item.source for item in candidate}))
    if len(sources) < min_sources:
        return None
    ids = tuple(item.obs_id for item in candidate)
    material = "\0".join((profile_id, *ids)).encode()
    voluntary_only = set(sources).issubset({"github", "jobs"})
    strength = min(0.45 if voluntary_only else 0.75, 0.2 + len(sources) * 0.15)
    qualifier = (
        "voluntary corroboration" if voluntary_only else "cross-source correlation"
    )
    matched_topics = _shared_topics(candidate)
    topic_note = (
        f" Shared topics: {', '.join(matched_topics)}."
        if matched_topics
        else " No shared topic was assumed."
    )
    return SignalCluster(
        cluster_id=f"cluster_{sha256(material).hexdigest()[:20]}",
        profile_id=profile_id,
        window_start=candidate[0].observed_at,
        window_end=candidate[-1].observed_at,
        sources=sources,
        observation_ids=ids,
        evidence_level="correlated",
        strength=strength,
        matched_topics=matched_topics,
        explanation=(
            f"{len(candidate)} observations from {len(sources)} source families "
            f"occurred within {window_days} days; this is {qualifier}, not proof "
            f"of an unannounced product.{topic_note}"
        ),
    )


def _shared_topics(observations: list[RawObservation]) -> tuple[str, ...]:
    by_topic: dict[str, set[str]] = {}
    for observation in observations:
        for topic in _observation_topics(observation):
            by_topic.setdefault(topic, set()).add(observation.source)
    return tuple(
        sorted(topic for topic, sources in by_topic.items() if len(sources) >= 2)
    )


def _observation_topics(observation: RawObservation) -> set[str]:
    payload = observation.payload
    values: list[str] = []
    for field in ("topics", "departments"):
        values.extend(str(value) for value in payload.get(field) or [])
    for field in ("title", "description", "releaseName", "domain"):
        if payload.get(field):
            values.append(str(payload[field]))
    words = {
        word
        for value in values
        for word in re.findall(r"[a-z0-9]+", value.casefold())
        if len(word) >= 4 and word not in {"engineer", "engineering", "systems"}
    }
    return words
