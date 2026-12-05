import asyncio

import httpx

from apps.api.main import create_app
from scripts.run_public_evidence_demo import run


def get(app, path: str, *, params: dict | None = None) -> httpx.Response:
    """Exercise the ASGI app without Starlette's Python 3.14 TestClient deadlock."""

    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, params=params)

    return asyncio.run(request())


def test_api_returns_health_sources_and_timeline(tmp_path) -> None:
    database = tmp_path / "api.sqlite"
    run(database)
    app = create_app(database_path=database)

    health = get(app, "/health")
    sources = get(app, "/sources", params={"early_only": True})
    timeline = get(
        app,
        "/timelines/au-acn:123456789",
        params={"company_name": "Example Systems Pty Ltd"},
    )

    assert health.status_code == 200
    assert health.json()["currentEvents"] == 7
    assert sources.status_code == 200
    assert all(source["preactivityEligible"] for source in sources.json()["sources"])
    assert timeline.status_code == 200
    assert timeline.json()["clusters"][0]["strength"] == "strong"
    assert all(event["firstSeen"] for event in timeline.json()["events"])


def test_api_returns_not_found_for_unknown_company(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "empty.sqlite")

    response = get(
        app,
        "/timelines/au-acn:missing", params={"company_name": "Missing Pty Ltd"}
    )

    assert response.status_code == 404


def test_demo_api_exposes_complete_automotive_investigation(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "demo.sqlite", demo_mode=True)

    response = get(app, "/snapshot/companies/general-motors/investigation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["datasetLabel"] == "Cached public snapshot"
    assert len(payload["events"]) == 3
    assert payload["filtering"] == {
        **payload["filtering"],
        "checked": 498,
        "filtered": 495,
        "retained": 3,
    }
    assert payload["interpretation"]["label"].startswith("Possible explanation")


def test_demo_routes_can_be_disabled(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "live.sqlite", demo_mode=False)

    assert get(app, "/demo/companies").status_code == 200
    assert get(app, "/snapshot/companies").status_code == 200
    assert get(app, "/snapshot/companies").json()["mode"] == "live"


def test_snapshot_discovery_exposes_universe_and_ranked_company_cards(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "discovery.sqlite", demo_mode=True)
    response = get(app, "/snapshot/discoveries")

    assert response.status_code == 200
    payload = response.json()
    assert payload["universe"]["registryMakeNames"] == 12348
    assert payload["universe"]["canonicalCompanies"] >= 20
    assert payload["rankings"][0]["entityRef"] == "us-manufacturer:general-motors"
    assert [company["id"] for company in payload["companies"]] == ["general-motors"]


def test_snapshot_sources_only_expose_sources_used_by_visible_signals(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "sources.sqlite", demo_mode=True)

    payload = get(app, "/snapshot/sources").json()

    assert payload["count"] == 3
    assert {source["id"] for source in payload["sources"]} == {
        "us_fcc_experimental", "us_nhtsa_vpic", "global_certificate_transparency"
    }
    assert all("technicalLabel" not in source for source in payload["sources"])


def test_live_routes_apply_noise_rules_and_preserve_review_details(tmp_path, monkeypatch):
    from copy import deepcopy

    from packages.collectors.signalmap_collectors.automotive_demo import (
        demo_public_events,
    )
    from packages.collectors.signalmap_collectors.store import EvidenceStore

    events = demo_public_events()
    ct = next(event for event in events if event["sourceId"] == "global_certificate_transparency")
    ct["evidence"]["capturedFields"] = {"DNS names": ["mail.onstar.com"]}
    original = deepcopy(events)
    monkeypatch.setattr(EvidenceStore, "current_events", lambda self: events)
    app = create_app(database_path=tmp_path / "noise.sqlite", demo_mode=False)

    discovery = get(app, "/discoveries").json()
    assert discovery["rankings"][0]["independentSources"] == 2
    assert ct["eventId"] not in discovery["rankings"][0]["eventIds"]
    assert get(app, "/companies").json()["companies"][0]["activeSourceFamilies"] == 2
    assert "global_certificate_transparency" not in {
        source["id"] for source in get(app, "/signal-sources").json()["sources"]
    }
    investigation = get(app, "/companies/general-motors/investigation").json()
    assert len(investigation["events"]) == 2
    assert len(investigation["allEvents"]) == 3
    noise = next(event for event in investigation["allEvents"] if event["eventId"] == ct["eventId"])
    assert noise["analysis"]["noiseFilter"]["kept"] is False
    assert noise["analysis"]["noiseFilter"]["filterVersion"] == "v2"
    assert sum(source["recordsChecked"] for source in investigation["collection"]["sources"]) == 3
    assert events == original
