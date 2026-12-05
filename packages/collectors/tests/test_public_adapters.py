from __future__ import annotations

import json
from pathlib import Path

import jsonschema

from packages.collectors.signalmap_collectors.adapters import (
    AcccAcquisitionsLiveAdapter,
    AcquisitionRegisterAdapter,
    AusTenderRssAdapter,
    CertificateLogAdapter,
    CompaniesHouseLiveAdapter,
    CompanyRegisterAdapter,
    FederalRegisterAdapter,
    NswPlanningLiveAdapter,
    PlanningApplicationAdapter,
    ProcurementOpportunityAdapter,
    SecFilingAdapter,
)
from packages.collectors.signalmap_collectors.catalog import require_valid_catalog
from packages.collectors.signalmap_collectors.evidence_correlation import (
    correlate_public_events,
)
from packages.collectors.signalmap_collectors.pipeline import SourceRecord, run_adapter
from packages.collectors.signalmap_collectors.store import EvidenceStore

ROOT = Path(__file__).parents[3]
FIXTURES = ROOT / "tests" / "fixtures" / "public"


def load(name: str):
    return json.loads((FIXTURES / name).read_text())


def test_representative_adapters_store_a_checkable_event_path(tmp_path) -> None:
    adapters = [
        CompanyRegisterAdapter(load("company_register.json")),
        PlanningApplicationAdapter(load("planning.json")),
        ProcurementOpportunityAdapter(load("procurement.json")),
        AcquisitionRegisterAdapter(load("acquisition.json")),
        CertificateLogAdapter(load("certificates.json"), entity_ref="au-acn:123456789"),
    ]
    with EvidenceStore(tmp_path / "public.sqlite") as store:
        results = [run_adapter(adapter, store) for adapter in adapters]
        events = store.current_events()

    assert all(result.new == 1 for result in results)
    assert len(events) == 5
    assert all(event["evidence"]["observedClaims"] for event in events)
    assert all(event["sourceRecordUrl"].startswith("https://") for event in events)
    schema = json.loads((ROOT / "schemas" / "public-event.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    )
    for event in events:
        validator.validate(event)


def test_correlation_requires_company_id_time_and_independent_sources(tmp_path) -> None:
    adapters = [
        PlanningApplicationAdapter(load("planning.json")),
        AcquisitionRegisterAdapter(load("acquisition.json")),
        CertificateLogAdapter(load("certificates.json"), entity_ref="au-acn:123456789"),
    ]
    with EvidenceStore(tmp_path / "correlation.sqlite") as store:
        for adapter in adapters:
            run_adapter(adapter, store)
        events = store.current_events()

    catalog = require_valid_catalog(ROOT / "config" / "sources" / "catalog.json")
    by_id = {source["id"]: source for source in catalog["sources"]}
    clusters = correlate_public_events(events, by_id, window_days=30)

    assert len(clusters) == 1
    assert clusters[0].entity_ref == "au-acn:123456789"
    assert clusters[0].strength == "strong"
    assert len(clusters[0].citations) == 3
    assert "not proof" in clusters[0].explanation


class FakeHttp:
    def __init__(self, response):
        self.response = response
        self.urls: list[str] = []
        self.headers: list[dict | None] = []

    def get_json(self, url: str, *, headers=None):
        self.urls.append(url)
        self.headers.append(headers)
        return self.response


class FakeTextHttp:
    def __init__(self, response: str, detail_response: str = ""):
        self.response = response
        self.detail_response = detail_response
        self.headers: list[dict | None] = []

    def get_text(self, url: str, *, headers=None):
        self.headers.append(headers)
        return self.response if url.endswith("rss.xml") else self.detail_response


def test_sec_current_reports_are_reproducible_and_not_labelled_as_proxy_votes():
    kwargs = {"cik": "1467858", "company_name": "General Motors", "source_id": "us_sec_proxy"}
    old = SecFilingAdapter(**kwargs, forms=["DEF 14A"])
    expanded = SecFilingAdapter(**kwargs, forms=["8-K", "DEF 14A"])
    assert old.checkpoint_key != expanded.checkpoint_key
    assert expanded.checkpoint_key == SecFilingAdapter(**kwargs, forms=["DEF 14A", "8-K"]).checkpoint_key
    event = expanded.parse(SourceRecord("filing-1", {
        "url": "https://www.sec.gov/Archives/example.htm", "filed_at": "2026-09-20",
        "form": "8-K",
    }), raw_hash="sha256:" + "a" * 64, fetched_at="2026-10-01T00:00:00Z").to_dict()
    assert event["eventType"] == "company_current_report_filed"
    assert event["timeClass"] == "post_event"
    assert event["subject"]["topics"] == ["company disclosure"]
    jsonschema.validate(json.loads(json.dumps(event)), json.loads((ROOT / "schemas/public-event.schema.json").read_text()))


class AcccHttp:
    def get_text(self, url: str, *, headers=None):
        return _accc_page()


def _accc_page() -> str:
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
</div><div class="acquisition-bottom-pagination"></div>
"""


def test_federal_register_adapter_filters_and_normalizes_exact_company_name() -> None:
    response = {
        "results": [
            {
                "document_number": "2026-10001",
                "title": "Example Systems Pty Ltd application",
                "abstract": "Notice of an application submitted by Example Systems Pty Ltd.",
                "publication_date": "2026-08-18",
                "html_url": "https://www.federalregister.gov/documents/2026/08/18/2026-10001/example",
                "type": "Notice",
                "agencies": [{"name": "Example Agency"}],
            },
            {
                "document_number": "2026-10002",
                "title": "Another company application",
                "publication_date": "2026-08-18",
                "html_url": "https://www.federalregister.gov/documents/2026/08/18/2026-10002/other",
            },
        ]
    }
    http = FakeHttp(response)
    adapter = FederalRegisterAdapter(
        "Example Systems Pty Ltd", entity_ref="au-acn:123456789", http=http
    )

    batch = adapter.fetch("2026-08-01")
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "1" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert len(batch.records) == 1
    assert batch.next_cursor == "2026-08-18"
    assert "conditions%5Bpublication_date%5D%5Bgte%5D=2026-08-01" in http.urls[0]
    assert event.source_id == "us_federal_register"
    assert event.entities[0].entity_ref == "au-acn:123456789"


def test_nsw_live_feed_does_not_guess_the_applicant() -> None:
    http = FakeHttp(
        {
            "PageSize": 1,
            "PageNumber": 1,
            "TotalPages": 1,
            "Application": [
                {
                    "PlanningPortalApplicationNumber": "PAN-1001",
                    "DateLastUpdated": "2026-08-18T03:00:00",
                    "LodgementDate": "2026-08-10",
                    "ApplicationStatus": "Under Assessment",
                    "CouncilApplicationNumber": "DA-1",
                    "CostOfDevelopment": 250000,
                    "Council": {"CouncilName": "Example City Council"},
                    "DevelopmentType": [{"DevelopmentType": "Data centre"}],
                    "Location": [{"FullAddress": "Example Road, NSW"}],
                }
            ],
        }
    )
    adapter = NswPlanningLiveAdapter(http=http, page_size=1)

    batch = adapter.fetch("2026-08-01T00:00:00Z")
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "5" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert event.entities[0].role == "authority"
    assert event.entities[0].observed_name == "Example City Council"
    assert all(entity.role != "applicant" for entity in event.entities)
    assert event.locations == ("Example Road, NSW",)
    assert http.headers[0]["PageSize"] == "1"


def test_nsw_live_feed_uses_submission_date_when_lodgement_is_missing() -> None:
    adapter = NswPlanningLiveAdapter(http=FakeHttp({}))
    record = SourceRecord(
        "PAN-1002",
        {
            "PlanningPortalApplicationNumber": "PAN-1002",
            "SubmissionDate": "2026-08-11",
            "DateLastUpdated": "2026-08-18T03:00:00Z",
            "Council": {"CouncilName": "Example Council"},
            "DevelopmentType": [],
            "Location": [],
        },
    )

    event = adapter.parse(
        record,
        raw_hash="sha256:" + "8" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert event.official_published_at == "2026-08-11T00:00:00Z"
    assert event.event_type == "development_application_published"
    assert event.captured_fields["dateBasis"] == "SubmissionDate"


def test_austender_rss_keeps_metadata_but_not_tender_description() -> None:
    http = FakeTextHttp(
        """\
<rss version="2.0"><channel><title>AusTender Current ATM List</title><item>
<title>ATM-100: Secure hosting procurement</title>
<link>https://www.tenders.gov.au/Atm/Show/22222222-2222-2222-2222-222222222222</link>
<description>Material that is not copied into the event</description>
<guid>https://www.tenders.gov.au/Atm/Show/22222222-2222-2222-2222-222222222222</guid>
<pubDate>Tue, 18 Aug 2026 00:00:00 GMT</pubDate>
</item></channel></rss>""",
        """\
<script>dataLayer.push({
'atmAgencyName': 'Department of Example',
'atmCategoryCode': '43000000',
'atmCategoryTitle': 'Technology equipment',
'atmType': 'Request for Tender',
'atmLocationState': 'NSW, VIC'
});</script>
<label for="CloseDate">Close Date &amp; Time</label>:
<div class="list-desc-inner">25-Aug-2026 1:00 pm <span>(ACT Local Time)</span></div>
""",
    )
    adapter = AusTenderRssAdapter(http=http, detail_records=1, detail_delay_seconds=0)

    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "6" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert batch.next_cursor == "2026-08-18T00:00:00Z"
    assert "description" not in batch.records[0].payload
    assert event.entities[0].role == "buyer"
    assert event.entities[0].observed_name == "Department of Example"
    assert event.entities[0].entity_ref.startswith("unresolved:")
    assert event.planned_or_effective_at == "2026-08-25T03:00:00Z"
    assert event.locations == ("NSW", "VIC")
    assert event.captured_fields["categoryCode"] == "43000000"
    assert http.headers[0]["User-Agent"].startswith("Mozilla/5.0 (compatible;")


def test_accc_live_register_keeps_explicit_company_roles_and_status() -> None:
    adapter = AcccAcquisitionsLiveAdapter(
        http=AcccHttp(), max_pages=1, page_delay_seconds=0
    )

    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "7" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert batch.next_cursor == "2026-08-17T12:00:00Z"
    assert [(entity.observed_name, entity.role) for entity in event.entities] == [
        ("Acme Holdings Pty Ltd", "acquirer"),
        ("Target Co Pty Ltd", "target"),
    ]
    assert event.captured_fields["status"] == "Under assessment"
    assert event.captured_fields["stage"] == "Phase 1 - initial assessment"


def test_companies_house_live_adapter_uses_exact_name_and_public_id() -> None:
    http = FakeHttp(
        {
            "total_results": 1,
            "items": [
                {
                    "company_number": "01234567",
                    "title": "Example Systems Limited",
                    "date_of_creation": "2026-07-28",
                    "company_status": "active",
                }
            ],
        }
    )
    adapter = CompaniesHouseLiveAdapter(
        "Example Systems Limited", api_key="test-key", http=http
    )

    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "3" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert batch.records[0].record_id == "01234567"
    assert event.entities[0].stable_id == "01234567"
    assert event.entities[0].match_confidence == 1
    assert http.headers[0]["Authorization"].startswith("Basic ")


def test_sec_adapter_keeps_only_selected_early_forms() -> None:
    http = FakeHttp(
        {
            "filings": {
                "recent": {
                    "accessionNumber": ["0000123456-26-000001", "0000123456-26-000002"],
                    "form": ["S-1", "8-K"],
                    "filingDate": ["2026-08-10", "2026-08-11"],
                    "primaryDocument": ["s-1.htm", "8-k.htm"],
                }
            }
        }
    )
    adapter = SecFilingAdapter(
        cik="123456",
        company_name="Example Systems Inc",
        forms=("S-1", "F-1"),
        source_id="us_sec_registration",
        http=http,
    )

    batch = adapter.fetch("2026-08-01")
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "4" * 64,
        fetched_at="2026-08-19T00:00:00Z",
    )

    assert len(batch.records) == 1
    assert event.captured_fields["form"] == "S-1"
    assert event.entities[0].stable_id == "0000123456"
    assert event.source_record_url.endswith("/s-1.htm")


def test_unresolved_names_are_not_correlated() -> None:
    raw = "sha256:" + "2" * 64
    planning = PlanningApplicationAdapter(
        [
            {
                "source_record_id": "DA-1",
                "applicant_name": "Similar Name Pty Ltd",
                "lodged_at": "2026-08-01",
                "description": "Proposed works",
                "url": "https://example.gov/DA-1",
            }
        ]
    )
    record = SourceRecord("DA-1", planning.records[0])
    event = planning.parse(
        record, raw_hash=raw, fetched_at="2026-08-02T00:00:00Z"
    ).to_dict()

    assert (
        correlate_public_events([event, event], {"au_nsw_online_da": {"tier": "A"}})
        == []
    )
