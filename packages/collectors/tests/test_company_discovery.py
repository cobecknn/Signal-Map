from packages.collectors.signalmap_collectors.automotive_demo import demo_public_events
from packages.collectors.signalmap_collectors.company_graph import (
    load_automotive_graph,
    resolve_domain,
    resolve_name,
)
from packages.collectors.signalmap_collectors.discovery import (
    company_cards,
    rank_discoveries,
)
from packages.collectors.signalmap_collectors.investigation import (
    build_live_investigation,
)


def test_automotive_graph_resolves_aliases_and_owned_domains() -> None:
    graph = load_automotive_graph("config/automotive-universe.json")
    assert len(graph) >= 20
    assert (
        resolve_name("General Motors Research Corporation", graph).company_id
        == "general-motors"
    )
    assert resolve_domain("developer.onstar.com", graph).company_id == "general-motors"
    assert resolve_name("unknown fabrication ltd", graph) is None


def test_discovery_ranking_is_derived_from_events_and_independence() -> None:
    events = demo_public_events()
    catalog = {event["sourceId"]: {"tier": "A"} for event in events}
    ranked = rank_discoveries(events, catalog, window_days=30)
    assert ranked[0]["entityRef"] == "us-manufacturer:general-motors"
    assert ranked[0]["recentEvents"] == 3
    assert ranked[0]["independentSources"] == 3
    assert ranked[0]["hasCrossSourceCluster"] is True
    assert ranked[0]["baselineReady"] is False
    assert ranked[0]["signalStrength"]["dimensions"]


def test_routine_rows_from_one_feed_update_count_as_one_change() -> None:
    events = demo_public_events()
    nhtsa = next(event for event in events if event["sourceId"] == "us_nhtsa_vpic")
    second_model = {
        **nhtsa,
        "eventId": "event_second_vehicle_model",
        "sourceRecordId": "second-vehicle-model",
    }
    catalog = {event["sourceId"]: {"tier": "A"} for event in events}

    ranking = rank_discoveries([*events, second_model], catalog, window_days=30)[0]

    assert len(ranking["eventIds"]) == 4
    assert ranking["recentEvents"] == 3


def test_single_source_activity_is_not_promoted_or_displayed() -> None:
    events = demo_public_events()
    graph = load_automotive_graph("config/automotive-universe.json")
    catalog = {event["sourceId"]: {"tier": "A"} for event in events}

    ranked = rank_discoveries(events[:1], catalog, window_days=30)

    assert ranked == []
    assert company_cards(graph, ranked) == []


def test_company_graph_includes_cross_industry_search_targets() -> None:
    graph = load_automotive_graph("config/automotive-universe.json")

    assert {company.industry for company in graph} >= {
        "Automotive", "Technology", "Pharmaceuticals", "Energy"
    }


def test_live_signal_builds_a_complete_customer_investigation() -> None:
    events = demo_public_events()
    graph = load_automotive_graph("config/automotive-universe.json")
    company = next(item for item in graph if item.company_id == "general-motors")
    catalog = {
        event["sourceId"]: {"tier": "A", "name": event["analysis"]["sourceLabel"]}
        for event in events
    }

    investigation = build_live_investigation(company, events, catalog)

    assert investigation is not None
    assert investigation["company"]["id"] == "general-motors"
    assert len(investigation["events"]) == 3
    assert investigation["interpretation"]["title"] == (
        "Possible connected-product testing and service preparation"
    )


def test_analysis_does_not_depend_on_database_insertion_order() -> None:
    from copy import deepcopy

    events = demo_public_events()
    tied = deepcopy(events[0])
    tied["eventId"] = "event_tied_date"
    tied["subject"]["summary"] = "Another public observation at the same time"
    events.append(tied)
    graph = load_automotive_graph("config/automotive-universe.json")
    company = next(item for item in graph if item.company_id == "general-motors")
    catalog = {event["sourceId"]: {"tier": "A"} for event in events}
    assert rank_discoveries(events, catalog) == rank_discoveries(list(reversed(events)), catalog)
    assert build_live_investigation(company, events, catalog) == build_live_investigation(company, list(reversed(events)), catalog)
