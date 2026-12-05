from __future__ import annotations

import json
from pathlib import Path

from packages.collectors.signalmap_collectors.collection_runner import (
    collect_broad_sources,
    collect_target,
)
from packages.collectors.signalmap_collectors.store import EvidenceStore
from packages.collectors.signalmap_collectors.targets import (
    CareersTarget,
    CompanyTarget,
)

ROOT = Path(__file__).parents[3]
FIXTURES = ROOT / "tests" / "fixtures"


def load(relative_path: str):
    return json.loads((FIXTURES / relative_path).read_text())


class RoutingHttp:
    def get_json(self, url: str, *, headers=None):
        if "federalregister.gov" in url:
            return {"results": []}
        if "/orgs/" in url:
            return load("github/repositories.json")
        if "/releases" in url:
            return load("github/releases.json")
        if "greenhouse.io" in url:
            return load("jobs/greenhouse.json")
        if "rdap.org" in url:
            return load("rdap/domain.json")
        raise AssertionError(f"unexpected URL: {url}")


class GitHubFailureHttp(RoutingHttp):
    def get_json(self, url: str, *, headers=None):
        if "/orgs/" in url:
            raise RuntimeError("GitHub is temporarily unavailable")
        return super().get_json(url, headers=headers)


class BroadHttp:
    def get_json(self, url: str, *, headers=None):
        assert "OnlineDA" in url
        return {
            "TotalPages": 1,
            "Application": [
                {
                    "PlanningPortalApplicationNumber": "PAN-2001",
                    "LodgementDate": "2026-08-18",
                    "DateLastUpdated": "2026-08-19T01:00:00Z",
                    "Council": {"CouncilName": "Example Council"},
                    "DevelopmentType": [{"DevelopmentType": "Warehouse"}],
                    "Location": [{"FullAddress": "Example Road, NSW"}],
                }
            ],
        }

    def get_text(self, url: str, *, headers=None):
        if url.endswith("/public_data/rss/rss.xml"):
            return """\
<rss version="2.0"><channel><title>AusTender Current ATM List</title><item>
<title>ATM-1: Example procurement</title>
<link>https://www.tenders.gov.au/Atm/Show/11111111-1111-1111-1111-111111111111</link>
<guid>https://www.tenders.gov.au/Atm/Show/11111111-1111-1111-1111-111111111111</guid>
<pubDate>Tue, 18 Aug 2026 00:00:00 GMT</pubDate>
</item></channel></rss>"""
        if "accc.gov.au/public-registers/" in url:
            return """\
<div class="view-content"><div class="views-row">
<a href="/public-registers/acquisitions-and-mergers-registers/acquisitions-register/acme-target">
<div><h3>Acme - Target Co</h3></div>
<div><h3 class="field__label">Acquisition status</h3><div class="field__item">Under assessment</div></div>
<div><h3 class="field__label">Type</h3><div class="field__item">Notification</div></div>
<div><h3 class="field__label">Case number</h3><div class="field__item">MN-10001</div></div>
<div><h3 class="field__label">Stage</h3><div class="field__item">Phase 1 - initial assessment</div></div>
<time datetime="2026-08-17T12:00:00Z">17 Aug 2026</time></a>
<h3 class="field__label">Acquirer(s)</h3>
<span class="field_acccgov_name">Acme Holdings Pty Ltd</span>
<h3 class="field__label">Target(s) or vendor(s)</h3>
<span class="field_acccgov_name">Target Co Pty Ltd</span>
<h3 class="field__label">ANZSIC code(s)</h3>
</div><div class="acquisition-bottom-pagination"></div>"""
        assert "/Atm/Show/" in url
        return """\
<script>dataLayer.push({
'atmAgencyName': 'Department of Example',
'atmCategoryCode': '43000000',
'atmCategoryTitle': 'Technology equipment',
'atmType': 'Request for Tender',
'atmLocationState': 'NSW'
});</script>"""


class NswFailureHttp(BroadHttp):
    def get_json(self, url: str, *, headers=None):
        raise RuntimeError("NSW Planning is temporarily unavailable")


def test_scheduled_runner_keeps_supporting_sources_in_the_same_store(tmp_path) -> None:
    target = CompanyTarget(
        profile_id="profile-example",
        legal_name="Example Systems Pty Ltd",
        entity_ref="au-acn:123456789",
        aliases=(),
        domains=("example.com",),
        github_orgs=("acme-labs",),
        careers=(CareersTarget("greenhouse", "acmelabs"),),
        rdap_domains=("orbit-preview.example",),
    )
    with EvidenceStore(tmp_path / "scheduled.sqlite") as store:
        result = collect_target(target, store, environment={}, http=RoutingHttp())
        repeated = collect_target(target, store, environment={}, http=RoutingHttp())
        events = store.current_events()
        health = store.source_health()

    assert result["profileId"] == "profile-example"
    assert len(events) == 4
    assert {event["sourceId"] for event in events} == {
        "global_voluntary_company_activity",
        "global_domain_rdap",
    }
    assert (
        next(item for item in repeated["sources"] if item["source"] == "github")[
            "observed"
        ]
        == 0
    )
    assert (
        next(
            item for item in repeated["sources"] if item["source"] == "jobs:greenhouse"
        )["observed"]
        == 0
    )
    assert all(item["status"] == "ok" for item in health)


def test_one_supporting_source_failure_does_not_stop_the_others(tmp_path) -> None:
    target = CompanyTarget(
        profile_id="profile-example",
        legal_name="Example Systems Pty Ltd",
        entity_ref="au-acn:123456789",
        aliases=(),
        domains=(),
        github_orgs=("acme-labs",),
        careers=(CareersTarget("greenhouse", "acmelabs"),),
        rdap_domains=("orbit-preview.example",),
    )
    with EvidenceStore(tmp_path / "partial.sqlite") as store:
        result = collect_target(target, store, environment={}, http=GitHubFailureHttp())
        events = store.current_events()

    by_source = {item["source"]: item for item in result["sources"]}
    assert by_source["github"]["status"] == "failed"
    assert by_source["jobs:greenhouse"]["status"] == "ok"
    assert by_source["rdap"]["status"] == "ok"
    assert len(events) == 2


def test_scheduled_broad_sources_keep_unassigned_records_out_of_company_clusters(
    tmp_path,
) -> None:
    with EvidenceStore(tmp_path / "broad.sqlite") as store:
        result = collect_broad_sources(store, http=BroadHttp())
        repeated = collect_broad_sources(store, http=BroadHttp())
        events = store.current_events()
        health = store.source_health()

    assert result["scope"] == "broad-public-sources"
    assert {event["sourceId"] for event in events} == {
        "au_accc_acquisitions",
        "au_nsw_online_da",
        "au_austender_opportunities",
    }
    assert all(
        entity["entity_ref"].startswith("unresolved:") or entity["role"] == "authority"
        for event in events
        for entity in event["entities"]
    )
    assert sum(item["new"] for item in repeated["sources"]) == 0
    assert all(item["status"] == "ok" for item in health)


def test_one_broad_source_failure_does_not_stop_the_others(tmp_path) -> None:
    with EvidenceStore(tmp_path / "broad-partial.sqlite") as store:
        result = collect_broad_sources(store, http=NswFailureHttp())
        events = store.current_events()

    by_source = {item["source"]: item for item in result["sources"]}
    assert by_source["au_nsw_online_da"]["status"] == "failed"
    assert by_source["au_austender_opportunities"]["status"] == "ok"
    assert by_source["au_accc_acquisitions"]["status"] == "ok"
    assert {event["sourceId"] for event in events} == {
        "au_austender_opportunities",
        "au_accc_acquisitions",
    }
