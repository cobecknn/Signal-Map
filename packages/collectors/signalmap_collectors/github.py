"""GitHub organisation activity collection and change detection."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from .http import JsonHttpClient
from .models import RawObservation, normalize_timestamp, observation_id


@dataclass(slots=True)
class GitHubBaseline:
    repositories: dict[str, dict[str, Any]] = field(default_factory=dict)
    releases: set[str] = field(default_factory=set)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repositories": self.repositories,
            "releases": sorted(self.releases),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any] | None) -> GitHubBaseline:
        if not value:
            return cls()
        repositories = value.get("repositories") or {}
        releases = value.get("releases") or []
        if not isinstance(repositories, Mapping) or not isinstance(releases, list):
            raise TypeError("saved GitHub baseline is invalid")
        return cls(
            repositories={str(key): dict(item) for key, item in repositories.items()},
            releases={str(item) for item in releases},
        )


class GitHubCollector:
    """Collect public repository changes without treating absence as evidence."""

    def __init__(
        self, http: JsonHttpClient | None = None, *, token: str | None = None
    ) -> None:
        self.http = http or JsonHttpClient()
        self.token = token

    def fetch_repositories(self, organization: str) -> list[dict[str, Any]]:
        org = quote(organization, safe="")
        url = f"https://api.github.com/orgs/{org}/repos?type=public&per_page=100"
        result = self.http.get_json(
            url,
            headers=self._headers(),
        )
        if not isinstance(result, list):
            raise TypeError("GitHub repositories response must be a list")
        return result

    def fetch_releases(self, full_name: str) -> list[dict[str, Any]]:
        repository = quote(full_name, safe="/")
        url = f"https://api.github.com/repos/{repository}/releases?per_page=100"
        result = self.http.get_json(url, headers=self._headers())
        if not isinstance(result, list):
            raise TypeError("GitHub releases response must be a list")
        return result

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def parse(
        self,
        *,
        profile_id: str,
        organization: str,
        repositories: Iterable[Mapping[str, Any]],
        releases_by_repository: Mapping[str, Iterable[Mapping[str, Any]]] | None = None,
        baseline: GitHubBaseline | None = None,
        first_seen: str | None = None,
    ) -> tuple[list[RawObservation], GitHubBaseline]:
        previous = baseline or GitHubBaseline()
        current = GitHubBaseline(
            repositories={
                key: dict(value) for key, value in previous.repositories.items()
            },
            releases=set(previous.releases),
        )
        observations: list[RawObservation] = []

        for repository in repositories:
            repo_id = str(_required(repository, "id"))
            full_name = str(_required(repository, "full_name"))
            snapshot = {
                "description": repository.get("description"),
                "topics": sorted(repository.get("topics") or []),
            }
            old_snapshot = previous.repositories.get(repo_id)
            if old_snapshot is None:
                observations.append(
                    _repository_observation(
                        profile_id,
                        organization,
                        repository,
                        "repository_created",
                        first_seen,
                    )
                )
            else:
                if old_snapshot.get("description") != snapshot["description"]:
                    observations.append(
                        _repository_observation(
                            profile_id,
                            organization,
                            repository,
                            "description_changed",
                            first_seen,
                        )
                    )
                if sorted(old_snapshot.get("topics") or []) != snapshot["topics"]:
                    observations.append(
                        _repository_observation(
                            profile_id,
                            organization,
                            repository,
                            "topics_changed",
                            first_seen,
                        )
                    )
            current.repositories[repo_id] = snapshot

            for release in (releases_by_repository or {}).get(full_name, []):
                # A token can expose drafts. They are not public observations and
                # must not suppress the same release when it is published later.
                if release.get("draft", False):
                    continue
                release_id = f"{repo_id}:{_required(release, 'id')}"
                if release_id not in current.releases:
                    observations.append(
                        _release_observation(profile_id, full_name, release, first_seen)
                    )
                current.releases.add(release_id)

        return observations, current


def _repository_observation(
    profile_id: str,
    organization: str,
    repository: Mapping[str, Any],
    event_type: str,
    first_seen: str | None = None,
) -> RawObservation:
    repo_id = str(_required(repository, "id"))
    timestamp_field = (
        "created_at" if event_type == "repository_created" else "updated_at"
    )
    observed_at = normalize_timestamp(str(_required(repository, timestamp_field)))
    source_record_id = f"repo:{repo_id}:{event_type}:{observed_at}"
    return RawObservation(
        obs_id=observation_id("github", profile_id, source_record_id),
        profile_id=profile_id,
        source="github",
        observed_at=observed_at,
        first_seen=normalize_timestamp(first_seen) if first_seen else observed_at,
        payload={
            "eventType": event_type,
            "organization": organization,
            "repository": _required(repository, "full_name"),
            "description": repository.get("description"),
            "topics": sorted(repository.get("topics") or []),
            "visibility": repository.get("visibility", "public"),
        },
        source_url=str(_required(repository, "html_url")),
        raw_record_ref=f"github:repository:{repo_id}:{observed_at}",
    )


def _release_observation(
    profile_id: str,
    full_name: str,
    release: Mapping[str, Any],
    first_seen: str | None = None,
) -> RawObservation:
    release_id = str(_required(release, "id"))
    timestamp = release.get("published_at") or release.get("created_at")
    observed_at = normalize_timestamp(str(timestamp))
    return RawObservation(
        obs_id=observation_id("github", profile_id, f"release:{release_id}"),
        profile_id=profile_id,
        source="github",
        observed_at=observed_at,
        first_seen=normalize_timestamp(first_seen) if first_seen else observed_at,
        payload={
            "eventType": "release_published",
            "repository": full_name,
            "tagName": release.get("tag_name"),
            "releaseName": release.get("name"),
            "prerelease": bool(release.get("prerelease", False)),
        },
        source_url=str(_required(release, "html_url")),
        raw_record_ref=f"github:release:{release_id}:{observed_at}",
    )


def _required(record: Mapping[str, Any], key: str) -> Any:
    value = record.get(key)
    if value is None or value == "":
        raise ValueError(f"GitHub record is missing {key}")
    return value
