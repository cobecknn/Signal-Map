"""Collect free live sources for one monitored company."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from .adapters import (
    AcccAcquisitionsLiveAdapter,
    AusTenderRssAdapter,
    CompaniesHouseLiveAdapter,
    FederalRegisterAdapter,
    NswPlanningLiveAdapter,
    SecFilingAdapter,
)
from .bridge import store_observation
from .github import GitHubBaseline, GitHubCollector
from .http import JsonHttpClient
from .jobs import (
    CareersCollector,
    JobBaseline,
    parse_greenhouse_jobs,
    parse_lever_jobs,
    reconcile_job_observations,
)
from .pipeline import run_adapter
from .rdap import RdapCollector, parse_rdap_domain
from .store import EvidenceStore
from .targets import CompanyTarget


def collect_broad_sources(
    store: EvidenceStore, *, http: JsonHttpClient | None = None
) -> dict[str, Any]:
    """Collect source-wide records that cannot safely be assigned to a company."""

    http = http or JsonHttpClient()
    adapters = (
        NswPlanningLiveAdapter(http=http),
        AusTenderRssAdapter(http=http),
        AcccAcquisitionsLiveAdapter(http=http),
    )
    return {
        "scope": "broad-public-sources",
        "sources": [_collect_adapter(adapter, store) for adapter in adapters],
    }


def collect_target(
    target: CompanyTarget,
    store: EvidenceStore,
    *,
    environment: Mapping[str, str],
    max_github_repositories: int = 20,
    http: JsonHttpClient | None = None,
) -> dict[str, Any]:
    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    contact = environment.get("SIGNALMAP_CONTACT", "signalmap@example.invalid")
    http = http or JsonHttpClient(user_agent=f"SignalMap/0.1 contact: {contact}")
    results: list[dict[str, Any]] = []

    federal = FederalRegisterAdapter(
        target.legal_name, entity_ref=target.entity_ref, http=http
    )
    results.append(_collect_adapter(federal, store))

    companies_house_key = environment.get("COMPANIES_HOUSE_API_KEY")
    if target.companies_house_name and companies_house_key:
        company_adapter = CompaniesHouseLiveAdapter(
            target.companies_house_name, api_key=companies_house_key, http=http
        )
        results.append(_collect_adapter(company_adapter, store))

    if target.sec_cik:
        for source_id, forms in (
            ("us_sec_registration", ("S-1", "S-1/A", "F-1", "F-1/A")),
            ("us_sec_proxy", ("PREM14A", "DEFM14A", "SC TO-T", "SC 14D9")),
        ):
            sec = SecFilingAdapter(
                cik=target.sec_cik,
                company_name=target.legal_name,
                forms=forms,
                source_id=source_id,
                entity_ref=target.entity_ref,
                http=http,
            )
            results.append(_collect_adapter(sec, store))

    github = GitHubCollector(http=http, token=environment.get("GITHUB_TOKEN"))
    for organization in target.github_orgs:
        run_source = f"support_github:{target.profile_id}:{organization}"
        run_id = store.start_run(run_source)
        try:
            repositories = github.fetch_repositories(organization)[
                :max_github_repositories
            ]
            releases = {
                str(repository["full_name"]): github.fetch_releases(
                    str(repository["full_name"])
                )
                for repository in repositories
            }
            state_key = f"github:{target.profile_id}:{organization}"
            baseline = GitHubBaseline.from_dict(store.get_collector_state(state_key))
            observations, updated = github.parse(
                profile_id=target.profile_id,
                organization=organization,
                repositories=repositories,
                releases_by_repository=releases,
                baseline=baseline,
                first_seen=fetched_at,
            )
            counts = _store_supporting(
                store, observations, target=target, fetched_at=fetched_at
            )
            store.set_collector_state(state_key, updated.to_dict())
            fetched_count = len(repositories) + sum(
                len(items) for items in releases.values()
            )
            store.finish_run(
                run_id,
                status="ok",
                fetched_count=fetched_count,
                new_count=counts["new"],
                changed_count=counts["changed"],
            )
            results.append(
                {
                    "source": "github",
                    "status": "ok",
                    "fetched": fetched_count,
                    "observed": len(observations),
                    **counts,
                }
            )
        except Exception as error:  # noqa: BLE001
            _finish_failed_support_run(store, run_id, error)
            results.append(
                {"source": "github", "status": "failed", "error": str(error)}
            )

    careers = CareersCollector(http=http)
    for career in target.careers:
        run_source = f"support_jobs:{target.profile_id}:{career.provider}:{career.site}"
        run_id = store.start_run(run_source)
        try:
            if career.provider == "greenhouse":
                current = parse_greenhouse_jobs(
                    profile_id=target.profile_id,
                    board_token=career.site,
                    response=careers.fetch_greenhouse(career.site),
                    first_seen=fetched_at,
                )
            else:
                current = parse_lever_jobs(
                    profile_id=target.profile_id,
                    site=career.site,
                    response=careers.fetch_lever(career.site),
                    first_seen=fetched_at,
                )
            state_key = f"jobs:{target.profile_id}:{career.provider}:{career.site}"
            baseline = JobBaseline.from_dict(store.get_collector_state(state_key))
            observations, updated = reconcile_job_observations(
                current, baseline=baseline, detected_at=fetched_at
            )
            counts = _store_supporting(
                store, observations, target=target, fetched_at=fetched_at
            )
            store.set_collector_state(state_key, updated.to_dict())
            store.finish_run(
                run_id,
                status="ok",
                fetched_count=len(current),
                new_count=counts["new"],
                changed_count=counts["changed"],
            )
            results.append(
                {
                    "source": f"jobs:{career.provider}",
                    "status": "ok",
                    "fetched": len(current),
                    "observed": len(observations),
                    **counts,
                }
            )
        except Exception as error:  # noqa: BLE001
            _finish_failed_support_run(store, run_id, error)
            results.append(
                {
                    "source": f"jobs:{career.provider}",
                    "status": "failed",
                    "error": str(error),
                }
            )

    rdap = RdapCollector(http=http)
    for domain in target.rdap_domains:
        run_source = f"support_rdap:{target.profile_id}:{domain}"
        run_id = store.start_run(run_source)
        try:
            observation = parse_rdap_domain(
                profile_id=target.profile_id,
                response=rdap.fetch_domain(domain),
                first_seen=fetched_at,
            )
            counts = _store_supporting(
                store, [observation], target=target, fetched_at=fetched_at
            )
            store.finish_run(
                run_id,
                status="ok",
                fetched_count=1,
                new_count=counts["new"],
                changed_count=counts["changed"],
            )
            results.append({"source": "rdap", "status": "ok", "fetched": 1, **counts})
        except Exception as error:  # noqa: BLE001
            _finish_failed_support_run(store, run_id, error)
            results.append({"source": "rdap", "status": "failed", "error": str(error)})

    return {"profileId": target.profile_id, "sources": results}


def _run_result(result) -> dict[str, Any]:
    return {
        "source": result.source_id,
        "status": "ok",
        "fetched": result.fetched,
        "new": result.new,
        "changed": result.changed,
        "duplicates": result.duplicates,
    }


def _collect_adapter(adapter, store: EvidenceStore) -> dict[str, Any]:
    try:
        return _run_result(run_adapter(adapter, store))
    except Exception as error:  # noqa: BLE001
        return {
            "source": adapter.source_id,
            "status": "failed",
            "error": str(error),
        }


def _store_supporting(
    store: EvidenceStore,
    observations,
    *,
    target: CompanyTarget,
    fetched_at: str,
) -> dict[str, int]:
    counts = {"new": 0, "changed": 0, "duplicates": 0}
    for observation in observations:
        stored = store_observation(
            store,
            observation,
            company_name=target.legal_name,
            entity_ref=target.entity_ref,
            fetched_at=fetched_at,
        )
        if stored.change_type == "new":
            counts["new"] += 1
        elif stored.change_type == "duplicate":
            counts["duplicates"] += 1
        else:
            counts["changed"] += 1
    return counts


def _finish_failed_support_run(
    store: EvidenceStore, run_id: int, error: Exception
) -> None:
    store.finish_run(
        run_id,
        status="failed",
        fetched_count=0,
        new_count=0,
        changed_count=0,
        error=str(error),
    )
