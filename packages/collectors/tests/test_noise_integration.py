from copy import deepcopy

from packages.collectors.signalmap_collectors.automotive_demo import demo_public_events
from packages.collectors.signalmap_collectors.company_graph import load_automotive_graph
from packages.collectors.signalmap_collectors.discovery import rank_discoveries
from packages.collectors.signalmap_collectors.investigation import (
    build_live_investigation,
)
from packages.collectors.signalmap_collectors.noise import event_noise_decision


def certificate(names):
    event = deepcopy(next(e for e in demo_public_events() if e["sourceId"] == "global_certificate_transparency"))
    event["evidence"]["capturedFields"] = {"DNS names": names}
    return event


def test_ct_rules_handle_multiple_names_without_discarding_useful_names():
    assert not event_noise_decision(certificate(["*.example.com", "mail.example.com"]))["kept"]
    assert event_noise_decision(certificate(["*.example.com", "new-product.example.com"]))["kept"]
    assert event_noise_decision(certificate([]))["kept"]
    event = certificate(["status.example.com"])
    event["evidence"]["capturedFields"]["certificates"] = [{"commonName": "statuspage.io"}]
    assert not event_noise_decision(event)["kept"]
    event["evidence"]["capturedFields"] = {"hostname": "mail.example.com"}
    assert not event_noise_decision(event)["kept"]
    event["sourceId"] = "global_domain_rdap"
    assert event_noise_decision(event)["kept"]


def test_routine_ct_cannot_supply_a_second_independent_source():
    routine = certificate(["mail.example.com"])
    other = next(e for e in demo_public_events() if e["sourceId"] == "us_nhtsa_vpic")
    assert rank_discoveries([routine, other], {}) == []


def test_investigation_preserves_excluded_records_and_explains_counts():
    events = demo_public_events()
    routine = certificate(["mail.example.com"])
    routine["eventId"] = "routine-certificate"
    # A later routine record must not move the ranking's review window.
    routine["officialPublishedAt"] = "2030-01-01T00:00:00Z"
    events.append(routine)
    original = deepcopy(events)
    company = next(c for c in load_automotive_graph("config/automotive-universe.json") if c.company_id == "general-motors")
    result = build_live_investigation(company, events, {})
    assert result is not None
    assert len(result["events"]) == 3
    assert len(result["allEvents"]) == 4
    excluded = next(e for e in result["allEvents"] if e["eventId"] == routine["eventId"])
    assert excluded["analysis"]["noiseFilter"]["kept"] is False
    assert excluded["analysis"]["retentionReasons"] == ["email infrastructure: mail.example.com"]
    counts = result["filtering"]
    assert counts["checked"] == counts["retained"] + counts["filtered"]
    assert counts["filtered"] == sum(bucket["count"] for bucket in counts["buckets"])
    assert events == original
