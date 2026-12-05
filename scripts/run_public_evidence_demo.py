"""Run the full evidence path using safe sample records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from packages.collectors.signalmap_collectors.adapters import (
    AcquisitionRegisterAdapter,
    CertificateLogAdapter,
    PlanningApplicationAdapter,
)
from packages.collectors.signalmap_collectors.bridge import store_observation
from packages.collectors.signalmap_collectors.catalog import require_valid_catalog
from packages.collectors.signalmap_collectors.github import GitHubCollector
from packages.collectors.signalmap_collectors.jobs import parse_greenhouse_jobs
from packages.collectors.signalmap_collectors.pipeline import run_adapter
from packages.collectors.signalmap_collectors.policy import CollectionPolicy
from packages.collectors.signalmap_collectors.rdap import parse_rdap_domain
from packages.collectors.signalmap_collectors.store import EvidenceStore
from packages.collectors.signalmap_collectors.timeline import build_timeline

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
ENTITY_REF = "au-acn:123456789"
COMPANY_NAME = "Example Systems Pty Ltd"
FETCHED_AT = "2026-08-19T00:00:00Z"


def load(relative_path: str):
    return json.loads((FIXTURES / relative_path).read_text())


def run(database: Path) -> dict:
    catalog = require_valid_catalog(ROOT / "config" / "sources" / "catalog.json")
    policy = CollectionPolicy.load(ROOT / "config" / "collection-policy.json")
    by_id = {source["id"]: source for source in catalog["sources"]}
    official_adapters = [
        PlanningApplicationAdapter(load("public/planning.json")),
        AcquisitionRegisterAdapter(load("public/acquisition.json")),
        CertificateLogAdapter(load("public/certificates.json"), entity_ref=ENTITY_REF),
    ]
    github, _ = GitHubCollector().parse(
        profile_id="profile-example",
        organization="acme-labs",
        repositories=load("github/repositories.json"),
        releases_by_repository={"acme-labs/orbit-sdk": load("github/releases.json")},
    )
    jobs = parse_greenhouse_jobs(
        profile_id="profile-example",
        board_token="acmelabs",
        response=load("jobs/greenhouse.json"),
    )
    rdap = parse_rdap_domain(
        profile_id="profile-example", response=load("rdap/domain.json")
    )

    with EvidenceStore(
        database,
        max_record_bytes=policy.max_record_bytes,
        max_total_bytes=policy.max_total_bytes,
    ) as store:
        for adapter in official_adapters:
            run_adapter(adapter, store)
        for observation in [*github, *jobs, rdap]:
            store_observation(
                store,
                observation,
                company_name=COMPANY_NAME,
                entity_ref=ENTITY_REF,
                fetched_at=FETCHED_AT,
            )
        return build_timeline(
            store.current_events(),
            by_id,
            entity_ref=ENTITY_REF,
            company_name=COMPANY_NAME,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("signalmap-demo.sqlite"))
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    result = run(arguments.database)
    rendered = json.dumps(result, indent=2)
    if arguments.output:
        arguments.output.write_text(rendered + "\n")
    else:
        print(rendered)
