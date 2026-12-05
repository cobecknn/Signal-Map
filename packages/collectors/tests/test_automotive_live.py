from packages.collectors.signalmap_collectors.adapters import (
    CertificateTransparencyAdapter,
    FccExperimentalGrantsAdapter,
    FccGlobalGrantsAdapter,
    NhtsaMakeRegistry,
    NhtsaModelsAdapter,
)
from packages.collectors.signalmap_collectors.company_graph import load_automotive_graph


class TextHttp:
    def __init__(self, value: str):
        self.value = value

    def get_text(self, url: str, *, headers=None):
        return self.value


class JsonHttp:
    def __init__(self, value):
        self.value, self.urls = value, []

    def get_json(self, url: str, *, headers=None):
        self.urls.append(url)
        return self.value


def test_fcc_live_adapter_filters_feed_by_exact_configured_company_alias() -> None:
    feed = """<rss><channel>
    <item><title>File Number: 0547-EX-CN-2026, Callsign: WQ2XPU</title>
    <description>A grant was issued on 07/27/2026 to General Motors Research Corporation, experiment type: GPS Reradiator</description>
    <link>../reports/GetApplicationInfo.cfm?id_file_num=0547-EX-CN-2026</link><pubDate>Mon, 27 Jul 2026 07:37:00 EST</pubDate></item>
    <item><title>File Number: OTHER, Callsign: OTHER</title><description>A grant was issued on 07/27/2026 to Other Corp, experiment type: Radar</description><pubDate>Mon, 27 Jul 2026 07:37:00 EST</pubDate></item>
    </channel></rss>"""
    adapter = FccExperimentalGrantsAdapter(
        ("General Motors Research Corporation",), http=TextHttp(feed)
    )
    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "1" * 64,
        fetched_at="2026-08-26T05:30:00Z",
    )
    assert len(batch.records) == 1
    assert event.source_record_id == "0547-EX-CN-2026"
    assert event.independence_group == "wireless_regulator"
    assert event.entities[0].entity_ref == "us-manufacturer:general-motors"


def test_fcc_global_adapter_resolves_one_feed_to_multiple_graph_entities() -> None:
    feed = """<rss><channel>
    <item><title>File Number: GM-1, Callsign: WQ2XPU</title><description>A grant was issued on 07/27/2026 to General Motors Research Corporation, experiment type: GPS Reradiator</description><pubDate>Mon, 27 Jul 2026 07:37:00 EST</pubDate></item>
    <item><title>File Number: FORD-1, Callsign: WQ2XPF</title><description>A grant was issued on 07/27/2026 to Ford Motor Company, experiment type: Vehicle testing</description><pubDate>Mon, 27 Jul 2026 07:37:00 EST</pubDate></item>
    <item><title>File Number: OTHER-1, Callsign: WQ2XPO</title><description>A grant was issued on 07/27/2026 to Other Corp, experiment type: Radar</description><pubDate>Mon, 27 Jul 2026 07:37:00 EST</pubDate></item>
    </channel></rss>"""
    graph = load_automotive_graph("config/automotive-universe.json")
    adapter = FccGlobalGrantsAdapter(graph, http=TextHttp(feed))
    batch = adapter.fetch(None)
    assert {record.record_id for record in batch.records} == {"GM-1", "FORD-1"}


def test_nhtsa_adapter_deduplicates_rows_by_stable_model_id() -> None:
    http = JsonHttp(
        {
            "Results": [
                {
                    "Make_ID": 467,
                    "Make_Name": "CHEVROLET",
                    "Model_ID": 36838,
                    "Model_Name": "Bolt",
                },
                {
                    "Make_ID": 467,
                    "Make_Name": "CHEVROLET",
                    "Model_ID": 36838,
                    "Model_Name": "Bolt",
                },
            ]
        }
    )
    adapter = NhtsaModelsAdapter("chevrolet", 2027, http=http)
    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "2" * 64,
        fetched_at="2026-08-26T05:30:00Z",
    )
    assert len(batch.records) == 1
    assert event.source_record_id == "2027:467:36838"
    assert event.captured_fields["model"] == "Bolt"


def test_nhtsa_registry_is_a_broad_universe_source() -> None:
    registry = NhtsaMakeRegistry(http=JsonHttp({"Count": 2, "Results": [{"Make_ID": 1, "Make_Name": "FORD"}, {"Make_ID": 2, "Make_Name": "TESLA"}]}))
    assert [row["Make_Name"] for row in registry.fetch()] == ["FORD", "TESLA"]


def test_certificate_adapter_preserves_query_and_raw_certificate_fields() -> None:
    http = JsonHttp(
        [
            {
                "id": "16184239414",
                "dns_names": ["developer.onstar.com"],
                "not_before": "2026-07-30T00:00:00Z",
                "not_after": "2027-02-13T23:59:59Z",
                "cert_sha256": "a" * 64,
                "issuer": {"friendly_name": "DigiCert"},
            }
        ]
    )
    adapter = CertificateTransparencyAdapter(
        "onstar.com", after="14976817823", http=http
    )
    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0],
        raw_hash="sha256:" + "3" * 64,
        fetched_at="2026-08-26T05:30:00Z",
    )
    assert "after=14976817823" in event.source_record_url
    assert event.captured_fields["certificate SHA-256"] == "a" * 64
    assert event.entities[0].match_method == "domain_link"
