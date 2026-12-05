import asyncio

import httpx
import pytest

from apps.api.main import create_app
from packages.reporting.reporting import (
    DISCLAIMER,
    LlmEvidenceDescriber,
    LlmNarrativeWriter,
)


@pytest.fixture(autouse=True)
def rules_only(monkeypatch) -> None:
    """Never call a real model from tests, even when a developer has a key set."""
    monkeypatch.setenv("SIGNALMAP_LLM", "off")


def post(app, path: str, *, params: dict | None = None) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(path, params=params)

    return asyncio.run(request())


def get(app, path: str, *, params: dict | None = None) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, params=params)

    return asyncio.run(request())


def test_report_returns_cited_company_timeline(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True)

    payload = get(app, "/companies/general-motors/report").json()

    assert payload["profileId"] == "general-motors"
    assert payload["disclaimer"].startswith(DISCLAIMER)
    assert [citation["number"] for citation in payload["citations"]] == [1, 2, 3]
    assert payload["clusters"][0]["signals"] == [citation["obsId"] for citation in payload["citations"]]
    assert all(item["publishedAt"] and item["about"] for item in payload["evidence"])
    # The snapshot's score lives in the discovery ranking and is carried into the report.
    assert payload["scoring"]["overall"] == 59
    assert payload["outlook"]["likelihood"]["band"] == "Moderate"


def test_report_exports_html_and_markdown(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True)

    html = get(app, "/companies/general-motors/report", params={"format": "html"})
    markdown = get(app, "/companies/general-motors/report", params={"format": "markdown"})

    assert html.headers["content-type"].startswith("text/html")
    assert "SignalMap outlook: General Motors" in html.text
    assert 'id="source-3"' in html.text
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "attachment" in markdown.headers["content-disposition"]
    assert DISCLAIMER in markdown.text


def test_report_rejects_unknown_company_and_format(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True)

    assert get(app, "/companies/unknown/report").status_code == 404
    assert get(app, "/companies/general-motors/report", params={"format": "xlsx"}).status_code == 422


def test_report_uses_the_configured_narrative_writer(tmp_path) -> None:
    writer = LlmNarrativeWriter(lambda _: "Three public records mention General Motors [1][2][3].")
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True, narrative_writer=writer)

    payload = get(app, "/companies/general-motors/report").json()

    assert payload["narrativeMode"] == "llm"
    assert payload["narrative"] == "Three public records mention General Motors [1][2][3]."


def test_report_uses_the_configured_evidence_describer(tmp_path) -> None:
    def fake_qwen(prompt: str) -> str:
        numbers = [line.strip("[]") for line in prompt.splitlines() if line.startswith("[") and line.endswith("]")]
        return "\n".join(f"[{number}] Model description of record {number}." for number in numbers)

    describer = LlmEvidenceDescriber(fake_qwen)
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True, evidence_describer=describer)

    payload = get(app, "/companies/general-motors/report").json()

    assert payload["descriptionMode"] == "language model"
    first = payload["evidence"][0]
    assert first["description"] == "Model description of record 1."
    assert first["descriptionSource"] == "language model"
    assert first["about"]
    assert payload["narrativeMode"] == "rules"


def test_live_report_lists_every_record_including_excluded_ones(tmp_path, monkeypatch) -> None:
    from packages.collectors.signalmap_collectors.automotive_demo import (
        demo_public_events,
    )
    from packages.collectors.signalmap_collectors.store import EvidenceStore

    events = demo_public_events()
    ct = next(event for event in events if event["sourceId"] == "global_certificate_transparency")
    ct["evidence"]["capturedFields"] = {"DNS names": ["mail.onstar.com"]}
    monkeypatch.setattr(EvidenceStore, "current_events", lambda self: events)
    app = create_app(database_path=tmp_path / "live.sqlite", demo_mode=False, auto_collect=False)

    payload = get(app, "/companies/general-motors/report").json()

    assert len(payload["evidence"]) == 3
    statuses = {item["obsId"]: item["status"] for item in payload["evidence"]}
    assert statuses[ct["eventId"]] == "Excluded as routine"
    assert list(statuses.values()).count("Key record") == 2
    assert payload["scoring"]["dimensions"]


def test_any_company_can_be_added_and_gets_an_outlook(tmp_path, monkeypatch) -> None:
    from packages.collectors.signalmap_collectors.store import EvidenceStore

    record = {
        "eventId": "apple-cert",
        "sourceId": "global_certificate_transparency",
        "sourceRecordUrl": "https://crt.example/1",
        "officialPublishedAt": "2026-09-20T00:00:00Z",
        "entities": [{"entity_ref": "us-manufacturer:apple-inc"}],
        "subject": {"title": "Certificate", "summary": "New certificate for vision.apple.com", "topics": []},
        "evidence": {"observedClaims": [{"text": "A certificate names vision.apple.com"}], "capturedFields": {"DNS names": ["vision.apple.com"]}},
    }
    from apps.api.collection_jobs import CollectionJobs

    monkeypatch.setattr(EvidenceStore, "current_events", lambda self: [record])
    # Record the collection request instead of calling public sources.
    monkeypatch.setattr(CollectionJobs, "start", lambda self, company_id=None: {"status": "running", "companyId": company_id})
    app = create_app(database_path=tmp_path / "any.sqlite", demo_mode=False, auto_collect=False)

    added = post(app, "/companies", params={"name": "Apple Inc.", "domain": ["https://www.apple.com/"]})
    assert added.status_code == 201
    assert added.json()["id"] == "apple-inc"
    assert added.json()["created"] is True
    assert added.json()["domains"] == ["apple.com"]
    assert added.json()["collection"]["companyId"] == "apple-inc"
    assert post(app, "/companies", params={"name": "apple inc"}).json()["created"] is False
    assert (tmp_path / "any-companies.json").exists()

    payload = get(app, "/companies/apple-inc/report").json()
    assert payload["companyName"] == "Apple Inc."
    assert payload["outlook"]["hasSignal"] is False
    assert [item["obsId"] for item in payload["evidence"]] == ["apple-cert"]
    assert "[1]" in payload["narrative"]


def test_known_company_names_resolve_to_the_configured_company(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "known.sqlite", demo_mode=True)

    payload = post(app, "/companies", params={"name": "Microsoft"}).json()

    assert payload == {"id": "microsoft", "name": "Microsoft Corporation", "created": False, "domains": ["microsoft.com", "azure.com", "xbox.com"], "collection": None}


def test_bad_company_input_is_rejected(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "bad.sqlite", demo_mode=True)

    assert post(app, "/companies", params={"name": "Acme", "domain": ["not a domain"]}).status_code == 422
    assert post(app, "/companies", params={"name": "!!!"}).status_code == 422
    assert get(app, "/companies/never-added/report").status_code == 404


def test_snapshot_mode_reports_on_companies_without_records(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "snap.sqlite", demo_mode=True)

    payload = get(app, "/companies/ford/report").json()

    assert payload["evidence"] == []
    assert payload["outlook"]["likelihood"]["score"] == 0
    assert "has not collected any public records" in payload["narrative"]


class FakePublicSources:
    """NHTSA answers per make; every other source is unavailable."""

    def get_json(self, url: str, headers=None):
        if "vpic.nhtsa.dot.gov" not in url:
            raise OSError("source unavailable in tests")
        make = url.split("/make/")[1].split("/")[0]
        rows = [
            {"Make_ID": len(make), "Make_Name": make.upper(), "Model_ID": index, "Model_Name": name}
            for index, name in enumerate(("Alpha", "Beta", "Gamma"))
        ]
        if make.casefold() == "ford":
            # Like the real vPIC API, the make is matched by substring.
            rows.append({"Make_ID": 999, "Make_Name": "STANFORD CUSTOMS", "Model_ID": 9, "Model_Name": "Trailer"})
        return {"Results": rows}

    def get_text(self, url: str, headers=None):
        raise OSError("source unavailable in tests")


def test_each_company_report_only_uses_its_own_records(tmp_path) -> None:
    from packages.collectors.signalmap_collectors.automotive_live import (
        collect_automotive_universe,
    )

    database = tmp_path / "live.sqlite"
    collect_automotive_universe(database, company_ids=["general-motors", "ford"], model_year=2027, http=FakePublicSources())
    app = create_app(database_path=database, demo_mode=False, auto_collect=False)

    gm = get(app, "/companies/general-motors/report").json()
    ford = get(app, "/companies/ford/report").json()

    def makes(report):
        return {member["title"].split()[1] for item in report["evidence"] for member in item["records"]}

    assert makes(gm) == {"Chevrolet", "Cadillac", "Buick", "Gmc"}
    assert makes(ford) == {"Ford", "Lincoln"}
    # The vPIC model lists have no publication date: every make lookup in one
    # collection is one catalogue listing, so one evidence item and one change.
    assert len(ford["evidence"]) == 1
    assert len(gm["evidence"]) == 1
    assert ford["recordCount"] == 6
    assert ford["evidence"][0]["dated"] is False
    assert ford["outlook"]["trend"]["currentCount"] == 0  # a listing with no publication date is not timed activity
    # Neither company has records from two independent sources, but both stay listed.
    listed = {card["id"]: card["activityState"] for card in get(app, "/companies").json()["companies"] if card["activeSourceFamilies"]}
    assert listed == {"general-motors": "No grouped signal yet", "ford": "No grouped signal yet"}


@pytest.mark.parametrize(("fmt", "media_type", "magic"), [
    ("pdf", "application/pdf", b"%PDF"),
    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK"),
])
def test_report_downloads_as_pdf_and_word(tmp_path, fmt, media_type, magic) -> None:
    app = create_app(database_path=tmp_path / "report.sqlite", demo_mode=True)

    response = get(app, "/companies/general-motors/report", params={"format": fmt})

    assert response.status_code == 200
    assert response.headers["content-type"] == media_type
    assert response.headers["content-disposition"] == f'attachment; filename="signalmap-general-motors-report.{fmt}"'
    assert response.content.startswith(magic)


class NewCompanySources:
    """An FCC feed with a real grant to an added company and one to a look-alike name."""

    def get_text(self, url: str, headers=None):
        if "fcc.gov" not in url:
            raise OSError("source unavailable in tests")
        items = "".join(
            f"<item><title>File Number: {number}, Callsign: WX1</title><description>A grant was issued on 09/2{day}/2026 to {applicant}, "
            f"experiment type: Drone radio test</description><pubDate>Tue, 2{day} Sep 2026 15:00:00 +0000</pubDate></item>"
            for number, day, applicant in (("0701-EX-CN-2026", 2, "Northwind Robotics Inc"), ("0702-EX-CN-2026", 3, "Northwind Robotics Research Institute"))
        )
        return f"<rss><channel>{items}</channel></rss>"

    def get_json(self, url: str, headers=None):
        raise OSError("source unavailable in tests")


def test_an_added_company_is_listed_and_matched_by_the_same_rules(tmp_path, monkeypatch) -> None:
    from apps.api.collection_jobs import CollectionJobs
    from packages.collectors.signalmap_collectors.automotive_live import (
        collect_automotive_universe,
    )

    # Record the collection request; the test runs the collection itself with fake sources.
    monkeypatch.setattr(CollectionJobs, "start", lambda self, company_id=None: {"status": "running", "companyId": company_id})
    database = tmp_path / "live.sqlite"
    app = create_app(database_path=database, demo_mode=False, auto_collect=False)
    company_id = post(app, "/companies", params={"name": "Northwind Robotics"}).json()["id"]
    collect_automotive_universe(database, graph_path=database.with_name(f"{database.stem}-graph.json"), company_ids=[company_id], http=NewCompanySources())

    companies = {card["id"]: card["activityState"] for card in get(app, "/companies").json()["companies"] if card["activeSourceFamilies"]}
    home = {card["id"] for card in get(app, "/discoveries").json()["companies"] if card["activeSourceFamilies"]}
    report = get(app, f"/companies/{company_id}/report").json()

    assert companies == {company_id: "No grouped signal yet"}
    assert home == {company_id}
    assert [item["about"] for item in report["evidence"]] == [
        "The FCC lists experimental grant 0701-EX-CN-2026 for Drone radio test to Northwind Robotics Inc."
    ]
    assert report["forecast"]["headline"] == "No forecast written for Northwind Robotics: no local language model is configured"


def test_the_home_page_shows_the_latest_forecast_for_each_company(tmp_path) -> None:
    from packages.collectors.signalmap_collectors.automotive_live import (
        collect_automotive_universe,
    )

    database = tmp_path / "live.sqlite"
    collect_automotive_universe(database, company_ids=["ford"], model_year=2027, http=FakePublicSources())
    app = create_app(database_path=database, demo_mode=False, auto_collect=False)

    before = {card["id"]: card["forecast"] for card in get(app, "/discoveries").json()["companies"] if card["activeSourceFamilies"]}
    headline = get(app, "/companies/ford/report").json()["forecast"]["headline"]
    after = {card["id"]: card["forecast"] for card in get(app, "/discoveries").json()["companies"] if card["activeSourceFamilies"]}

    assert before == {"ford": None}
    assert after["ford"]["headline"] == headline
    assert next(card for card in get(app, "/companies").json()["companies"] if card["id"] == "ford")["forecast"]["headline"] == headline
    assert isinstance(after["ford"]["score"], int)
    assert after["ford"]["scoreName"] == "Evidence score"


def test_the_home_page_writes_missing_forecasts_in_the_background(tmp_path) -> None:
    import time

    from packages.collectors.signalmap_collectors.automotive_live import (
        collect_automotive_universe,
    )

    database = tmp_path / "live.sqlite"
    collect_automotive_universe(database, company_ids=["ford"], model_year=2027, http=FakePublicSources())
    app = create_app(database_path=database, demo_mode=False, auto_collect=False, prepare_forecasts=True)

    first = next(card for card in get(app, "/discoveries").json()["companies"] if card["id"] == "ford")
    assert first["forecast"] is None and first["forecastPending"] is True
    for _ in range(100):
        card = next(card for card in get(app, "/discoveries").json()["companies"] if card["id"] == "ford")
        if card["forecast"]:
            break
        time.sleep(0.05)

    assert card["forecast"]["headline"].startswith("No forecast written for Ford Motor Company")
    assert isinstance(card["forecast"]["score"], int)
    assert card["forecastPending"] is False


def test_a_company_added_during_a_collection_is_listed_straight_away(tmp_path) -> None:
    app = create_app(database_path=tmp_path / "live.sqlite", demo_mode=False, auto_collect=False)
    jobs_state = {"status": "running", "companyId": "general-motors"}

    async def scenario() -> tuple[dict, dict, dict]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            from apps.api import collection_jobs

            # Hold the first collection open so the second company has to wait.
            release = asyncio.Event()

            async def slow_run(self, company_id):
                self.state.update(jobs_state)
                await release.wait()

            original = collection_jobs.CollectionJobs._run
            collection_jobs.CollectionJobs._run = slow_run
            try:
                await client.post("/collection", params={"company_id": "general-motors"})
                added = (await client.post("/companies", params={"name": "Northwind Robotics"})).json()
                home = (await client.get("/discoveries")).json()
                companies = (await client.get("/companies")).json()
                report = (await client.get(f"/companies/{added['id']}/report")).json()
                release.set()
            finally:
                collection_jobs.CollectionJobs._run = original
            return home, companies, report

    home, companies, report = asyncio.run(scenario())

    card = next(card for card in home["companies"] if card["name"] == "Northwind Robotics")
    assert card["collecting"] is True and card["collectionLabel"] == "Waiting to collect"
    states = {item["name"]: item["activityState"] for item in companies["companies"]}
    assert states["Northwind Robotics"] == "Waiting to collect"
    assert states["Ford Motor Company"] == "Not collected yet"
    assert len(states) == 27
    assert report["collecting"] is True
