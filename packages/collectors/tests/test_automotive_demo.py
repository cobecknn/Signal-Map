from packages.collectors.signalmap_collectors.automotive_demo import (
    build_demo_investigation,
    demo_public_events,
)
from packages.collectors.signalmap_collectors.evidence_correlation import (
    correlate_public_events,
)


def test_automotive_fixture_preserves_observed_evidence_and_provenance() -> None:
    investigation = build_demo_investigation()

    assert investigation["company"]["name"] == "General Motors"
    assert investigation["mode"] == "snapshot"
    assert len(investigation["events"]) == 3
    assert {event["sourceId"] for event in investigation["events"]} == {
        "global_certificate_transparency",
        "us_nhtsa_vpic",
        "us_fcc_experimental",
    }
    assert all(event["analysis"]["classification"] == "observed" for event in investigation["events"])
    assert all(event["analysis"]["retentionReasons"] for event in investigation["events"])
    assert all(event["evidence"]["capturedFields"] for event in investigation["events"])
    assert investigation["interpretation"]["classification"] == "inferred"


def test_demo_filter_counts_are_derived_from_the_fixture() -> None:
    filtering = build_demo_investigation()["filtering"]

    assert filtering["checked"] == 498
    assert filtering["filtered"] == sum(bucket["count"] for bucket in filtering["buckets"])
    assert filtering["checked"] == filtering["filtered"] + filtering["retained"]


def test_company_history_makes_current_change_visible() -> None:
    baseline = build_demo_investigation()["baseline"]

    assert baseline["history"][-1]["count"] == 3
    assert max(point["count"] for point in baseline["history"][:-1]) == 1
    assert baseline["version"]


def test_same_source_duplicates_do_not_become_independent_evidence() -> None:
    events = demo_public_events()
    certificate = events[-1]
    duplicate = {**certificate, "eventId": "event_000000000000000000000001"}
    catalog = {"global_certificate_transparency": {"tier": "A"}}

    assert correlate_public_events([certificate, duplicate], catalog) == []


def test_demo_correlation_keeps_inspectable_reasons_and_versions() -> None:
    correlation = build_demo_investigation()["correlation"]

    assert len(correlation["sourceIds"]) == 3
    assert correlation["windowDays"] == 30
    assert "Found in three different public sources" in correlation["reasons"]
    assert correlation["version"]
