import asyncio
from datetime import datetime, timedelta, timezone
from threading import Event
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from apps.api.main import create_app
from packages.collectors.signalmap_collectors.automotive_live import (
    collect_automotive_universe,
)
from packages.collectors.signalmap_collectors.store import EvidenceStore


class PublicResponses:
    """Exercise real adapters and storage without calling public APIs."""

    def __init__(self, now, gate=None):
        self.now = now
        self.gate = gate
        self.urls = []

    def get_text(self, url, **kwargs):
        self.urls.append(url)
        if self.gate:
            assert self.gate.wait(5)
        return "<rss><channel /></rss>"

    def get_json(self, url, **kwargs):
        self.urls.append(url)
        if "certspotter" in url:
            query = parse_qs(urlparse(url).query)
            if "after" in query:
                return []
            domain = query["domain"][0]
            return [{"id": domain, "dns_names": [f"research.{domain}"], "not_before": self.now.isoformat(), "issuer": {"friendly_name": "Example CA"}}]
        if "data.sec.gov" in url:
            return {"filings": {"recent": {
                "accessionNumber": ["0001467858-26-000001"], "form": ["8-K"],
                "filingDate": [(self.now - timedelta(days=1)).date().isoformat()],
                "primaryDocument": ["report.htm"],
            }}}
        if "vpic" in url:
            return {"Results": []}
        if "federalregister" in url:
            return {"results": []}
        if "rdap" in url:
            raise OSError("Source temporarily unavailable")
        raise AssertionError(f"Unexpected public URL: {url}")


def test_two_fresh_stores_generate_the_same_analysis_and_retry_safely(tmp_path, monkeypatch):
    from packages.collectors.signalmap_collectors import pipeline

    now = datetime.now(timezone.utc).replace(microsecond=0)

    class FixedClock:
        @staticmethod
        def now(tz):
            return now

    monkeypatch.setattr(pipeline, "datetime", FixedClock)
    # Also verify collection configuration is independent of the launch directory.
    monkeypatch.chdir(tmp_path)
    outputs = []
    for machine in ("one", "two"):
        database = tmp_path / f"{machine}.sqlite"
        http = PublicResponses(now)
        result = collect_automotive_universe(database, company_ids=["general-motors"], http=http)
        assert result["status"] == "partial"
        assert any("domain=onstar.com" in url for url in http.urls)
        assert any("make/cadillac/" in url for url in http.urls)
        with EvidenceStore(database) as store:
            count = store.summary()["currentEvents"]
            events = store.current_events()
            assert count == 8  # Seven domains and one SEC current report.
            assert all(store.get_raw(event["evidence"]["rawContentHash"]) for event in events)
        repeated = collect_automotive_universe(database, company_ids=["general-motors"], http=http)
        assert repeated["store"]["currentEvents"] == count
        assert sum(item.get("new", 0) for item in repeated["results"]) == 0

        async def read(database=database):
            app = create_app(database_path=database, demo_mode=False, auto_collect=False)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                discovery = (await client.get("/discoveries")).json()
                investigation = await client.get("/companies/general-motors/investigation")
                assert investigation.status_code == 200
                return discovery, investigation.json()

        outputs.append(asyncio.run(read()))
    assert outputs[0] == outputs[1]
    discovery, investigation = outputs[0]
    assert discovery["rankings"][0]["independentSources"] == 2
    assert investigation["baseline"]["history"]
    assert investigation["signalStrength"]["overall"] > 0
    assert investigation["interpretation"]["evidenceIds"]
    assert investigation["filtering"]["checked"] == 8


def test_empty_startup_collects_in_background_and_coalesces_requests(tmp_path, monkeypatch):
    from apps.api import collection_jobs

    gate = Event()
    calls = []
    http = PublicResponses(datetime.now(timezone.utc), gate)

    def collect(database, **kwargs):
        calls.append(kwargs["company_ids"])
        return collect_automotive_universe(database, **{**kwargs, "company_ids": ["general-motors"], "http": http})

    monkeypatch.setattr(collection_jobs, "collect_automotive_universe", collect)

    async def scenario():
        app = create_app(database_path=tmp_path / "fresh.sqlite", demo_mode=False)
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            try:
                running = (await client.get("/collection")).json()
                assert running["status"] == "running"
                assert (await client.get("/health")).status_code == 200
                # Every tracked company is listed from the start, with its collection state.
                cards = (await client.get("/discoveries")).json()["companies"]
                assert cards and all(card["activeSourceFamilies"] == 0 and card["collecting"] for card in cards)
                duplicate = await client.post("/collection")
                assert duplicate.status_code == 202
                assert duplicate.json()["startedAt"] == running["startedAt"]
                assert (await client.post("/collection?company_id=missing")).status_code == 404
            finally:
                gate.set()
            for _ in range(300):
                status = (await client.get("/collection")).json()
                if status["status"] != "running":
                    break
                await asyncio.sleep(0.01)
            assert status["status"] == "partial"
            assert status["completed"] == status["total"]
            assert (await client.get("/discoveries")).json()["companies"][0]["id"] == "general-motors"
            assert len(calls) == 1
            assert calls[0] is None

    asyncio.run(scenario())


@pytest.mark.parametrize("snapshot,auto,populated", [(True, True, False), (False, False, False), (False, True, True)])
def test_startup_respects_snapshot_opt_out_and_existing_evidence(tmp_path, monkeypatch, snapshot, auto, populated):
    from apps.api import collection_jobs

    database = tmp_path / "existing.sqlite"
    if populated:
        collect_automotive_universe(database, company_ids=["general-motors"], http=PublicResponses(datetime.now(timezone.utc)))

    def unexpected(*args, **kwargs):
        pytest.fail("Startup should not collect")

    monkeypatch.setattr(collection_jobs, "collect_automotive_universe", unexpected)

    async def scenario():
        app = create_app(database_path=database, demo_mode=snapshot, auto_collect=auto)
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/collection")).json()["status"] == "idle"

    asyncio.run(scenario())


def test_background_failure_is_visible_and_can_be_retried(tmp_path, monkeypatch):
    from apps.api import collection_jobs

    def collect(*args, **kwargs):
        raise OSError("Network unavailable")

    monkeypatch.setattr(collection_jobs, "collect_automotive_universe", collect)

    async def scenario():
        jobs = collection_jobs.CollectionJobs(tmp_path / "retry.sqlite", tmp_path / "graph.json")
        jobs.start()
        await jobs.task
        assert jobs.state["status"] == "failed"
        assert jobs.state["error"] == "Network unavailable"
        monkeypatch.setattr(collection_jobs, "collect_automotive_universe", lambda *args, **kwargs: {"status": "ok", "results": []})
        jobs.start()
        await jobs.task
        assert jobs.state["status"] == "ok"
        assert "error" not in jobs.state

    asyncio.run(scenario())


def test_company_refresh_keeps_its_feed_checkpoint_separate(tmp_path):
    database = tmp_path / "scope.sqlite"
    http = PublicResponses(datetime.now(timezone.utc))
    collect_automotive_universe(database, company_ids=["general-motors"], http=http)
    collect_automotive_universe(database, company_ids=["ford"], http=http)
    with EvidenceStore(database) as store:
        keys = {row["source_id"] for row in store.connection.execute("SELECT source_id FROM checkpoints")}
    assert "us_fcc_experimental:companies:general-motors" in keys
    assert "us_fcc_experimental:companies:ford" in keys
    assert "us_fcc_experimental:global" not in keys
