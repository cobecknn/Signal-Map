from __future__ import annotations

import json
from pathlib import Path

import pytest

from packages.collectors.signalmap_collectors import (
    GitHubBaseline,
    GitHubCollector,
    JobBaseline,
    correlate_observations,
    parse_greenhouse_jobs,
    parse_lever_jobs,
    parse_rdap_domain,
    reconcile_job_observations,
)

FIXTURES = Path(__file__).parents[3] / "tests" / "fixtures"


def load_fixture(relative_path: str):
    return json.loads((FIXTURES / relative_path).read_text())


class HeaderHttp:
    def __init__(self) -> None:
        self.headers = None

    def get_json(self, url: str, *, headers=None):
        self.headers = headers
        return []


def test_github_collector_uses_optional_free_token() -> None:
    http = HeaderHttp()
    GitHubCollector(http=http, token="test-token").fetch_repositories("acme-labs")

    assert http.headers["Authorization"] == "Bearer test-token"


def test_github_collector_detects_new_repository_and_release() -> None:
    repositories = load_fixture("github/repositories.json")
    releases = load_fixture("github/releases.json")

    observations, baseline = GitHubCollector().parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        releases_by_repository={"acme-labs/orbit-sdk": releases},
    )

    assert [item.payload["eventType"] for item in observations] == [
        "repository_created",
        "release_published",
    ]
    assert observations[0].to_dict()["source"] == "github"
    assert baseline.repositories["101"]["topics"] == ["space", "telemetry"]
    assert "101:501" in baseline.releases


def test_github_collector_detects_description_and_topic_changes_once() -> None:
    repositories = load_fixture("github/repositories.json")
    baseline = GitHubBaseline(
        repositories={"101": {"description": "Old description", "topics": ["space"]}}
    )

    observations, updated = GitHubCollector().parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        baseline=baseline,
    )
    repeated, _ = GitHubCollector().parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        baseline=updated,
    )

    assert {item.payload["eventType"] for item in observations} == {
        "description_changed",
        "topics_changed",
    }
    assert repeated == []


def test_github_draft_is_detected_once_when_published() -> None:
    repositories = load_fixture("github/repositories.json")
    published = load_fixture("github/releases.json")[0]
    draft = {**published, "draft": True, "published_at": None}
    collector = GitHubCollector()
    initial, baseline = collector.parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        releases_by_repository={"acme-labs/orbit-sdk": [draft]},
    )
    assert [item.payload["eventType"] for item in initial] == ["repository_created"]
    assert baseline.releases == set()

    # Exercise the saved baseline used by scheduled collection, duplicate rows
    # in one response, and the next unchanged collection.
    observed, updated = collector.parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        releases_by_repository={"acme-labs/orbit-sdk": [published, published]},
        baseline=GitHubBaseline.from_dict(baseline.to_dict()),
    )
    repeated, _ = collector.parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=repositories,
        releases_by_repository={"acme-labs/orbit-sdk": [published]},
        baseline=updated,
    )
    assert len(observed) == 1
    assert observed[0].payload["eventType"] == "release_published"
    assert observed[0].observed_at == published["published_at"]
    assert observed[0].source_url == published["html_url"]
    assert updated.releases == {"101:501"}
    assert repeated == []


def test_greenhouse_and_lever_normalize_to_job_observations() -> None:
    greenhouse = parse_greenhouse_jobs(
        profile_id="profile-acme",
        board_token="acmelabs",
        response=load_fixture("jobs/greenhouse.json"),
    )
    lever = parse_lever_jobs(
        profile_id="profile-acme",
        site="acmelabs",
        response=load_fixture("jobs/lever.json"),
    )

    assert greenhouse[0].payload["provider"] == "greenhouse"
    assert greenhouse[0].payload["departments"] == ["Engineering"]
    assert lever[0].payload["provider"] == "lever"
    assert lever[0].observed_at.endswith("Z")


def test_job_baseline_detects_changes_and_removals_once() -> None:
    response = load_fixture("jobs/greenhouse.json")
    first = parse_greenhouse_jobs(
        profile_id="profile-acme", board_token="acmelabs", response=response
    )
    initial, baseline = reconcile_job_observations(
        first,
        baseline=JobBaseline(),
        detected_at="2026-08-19T00:00:00Z",
    )

    changed_response = json.loads(json.dumps(response))
    changed_response["jobs"][0]["title"] = "Senior Flight Software Engineer"
    changed = parse_greenhouse_jobs(
        profile_id="profile-acme",
        board_token="acmelabs",
        response=changed_response,
    )
    changes, changed_baseline = reconcile_job_observations(
        changed, baseline=baseline, detected_at="2026-08-20T00:00:00Z"
    )
    removals, empty_baseline = reconcile_job_observations(
        [], baseline=changed_baseline, detected_at="2026-08-21T00:00:00Z"
    )
    repeated, _ = reconcile_job_observations(
        [], baseline=empty_baseline, detected_at="2026-08-22T00:00:00Z"
    )

    assert initial[0].payload["eventType"] == "job_posting_observed"
    assert changes[0].payload["eventType"] == "job_posting_changed"
    assert changes[0].first_seen == "2026-08-20T00:00:00Z"
    assert removals[0].payload["eventType"] == "job_posting_removed"
    assert repeated == []


def test_rdap_preserves_low_attribution_and_omits_registrant_details() -> None:
    observation = parse_rdap_domain(
        profile_id="profile-acme", response=load_fixture("rdap/domain.json")
    )

    assert observation.payload == {
        "eventType": "domain_registered",
        "domain": "orbit-preview.example",
        "statuses": ["active"],
        "registrar": "Example Registrar",
        "attribution": "unverified",
    }
    assert observation.source_url == "https://rdap.org/domain/orbit-preview.example"


def test_correlation_requires_distinct_sources_and_caps_voluntary_evidence() -> None:
    github, _ = GitHubCollector().parse(
        profile_id="profile-acme",
        organization="acme-labs",
        repositories=load_fixture("github/repositories.json"),
    )
    jobs = parse_greenhouse_jobs(
        profile_id="profile-acme",
        board_token="acmelabs",
        response=load_fixture("jobs/greenhouse.json"),
    )

    clusters = correlate_observations([*github, *jobs], window_days=30)

    assert len(clusters) == 1
    assert clusters[0].sources == ("github", "jobs")
    assert clusters[0].strength <= 0.45
    assert clusters[0].matched_topics == ("telemetry",)
    assert "not proof" in clusters[0].explanation
    assert correlate_observations(github, window_days=30) == []


def test_correlation_rejects_invalid_window() -> None:
    with pytest.raises(ValueError, match="window_days"):
        correlate_observations([], window_days=0)
