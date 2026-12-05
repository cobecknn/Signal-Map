"""Small API for the source list, collector health and evidence timelines."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from apps.api.collection_jobs import CollectionJobs
from apps.api.companies import CompanyRegistry
from packages.collectors.signalmap_collectors.automotive_demo import (
    build_demo_investigation,
    demo_sources,
    discovery_snapshot,
)
from packages.collectors.signalmap_collectors.catalog import require_valid_catalog
from packages.collectors.signalmap_collectors.company_graph import matches_company
from packages.collectors.signalmap_collectors.coverage import deep_companies
from packages.collectors.signalmap_collectors.discovery import (
    company_cards,
    rank_discoveries,
)
from packages.collectors.signalmap_collectors.investigation import (
    build_live_investigation,
)
from packages.collectors.signalmap_collectors.noise import event_noise_decision
from packages.collectors.signalmap_collectors.store import EvidenceStore
from packages.collectors.signalmap_collectors.timeline import build_timeline
from packages.reporting.reporting import (
    EvidenceDescriber,
    NarrativeWriter,
    build_report,
    records_investigation,
    to_docx,
    to_html,
    to_markdown,
    to_pdf,
    writers_from_env,
)

ROOT = Path(__file__).parents[2]
DOCUMENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
logger = logging.getLogger(__name__)
PROVISIONAL_SECONDS = 180
UNIVERSE = ROOT / "config" / "automotive-universe.json"


def create_app(
    *,
    database_path: str | Path | None = None,
    catalog_path: str | Path | None = None,
    demo_mode: bool | None = None,
    auto_collect: bool | None = None,
    narrative_writer: NarrativeWriter | None = None,
    evidence_describer: EvidenceDescriber | None = None,
    prepare_forecasts: bool | None = None,
) -> FastAPI:
    database = Path(database_path or os.environ.get("SIGNALMAP_DB", "signalmap.sqlite"))
    catalog_file = Path(catalog_path or ROOT / "config" / "sources" / "catalog.json")
    configured_snapshot = os.environ.get(
        "SIGNALMAP_SNAPSHOT_MODE", os.environ.get("DEMO_MODE", "false")
    )
    demo_enabled = (
        demo_mode
        if demo_mode is not None
        else configured_snapshot.lower() not in {"0", "false", "no"}
    )

    registry = CompanyRegistry(
        UNIVERSE,
        Path(os.environ.get("SIGNALMAP_COMPANIES_FILE") or database.with_name(f"{database.stem}-companies.json")),
        database.with_name(f"{database.stem}-graph.json"),
    )
    if narrative_writer is None or evidence_describer is None:
        env_writer, env_describer = writers_from_env()
        narrative_writer = narrative_writer or env_writer
        evidence_describer = evidence_describer or env_describer
    # One local GPU: reports that call the model run one at a time, off the event loop.
    report_lock = threading.Lock()

    # The latest forecast headline per company, so the home page can show what Qwen wrote.
    forecasts_file = database.with_name(f"{database.stem}-forecasts.json")

    # The last report per company, reused while its records have not changed, so a page
    # refresh does not ask the model again. A provisional report is reused for a few minutes
    # even as records arrive, then rewritten; the final one is written when the company's checks finish.
    report_cache: dict[str, dict] = {}

    def locked_report(data: dict, strength: dict | None) -> dict:
        company_id = str(data["company"]["id"])
        note = "" if demo_enabled else jobs.progress_note(company_id)
        coverage = coverage_rows(company_id)
        key = hashlib.sha256(json.dumps(
            [sorted(str(event["eventId"]) for event in [*(data.get("events") or []), *(data.get("allEvents") or [])]),
             (strength or data.get("signalStrength") or {}).get("overall"), coverage, bool(note)],
            sort_keys=True, default=str,
        ).encode()).hexdigest()
        with report_lock:
            cached = report_cache.get(company_id)
            fresh = cached is not None and (
                cached["key"] == key
                or (note and cached["provisional"] and time.monotonic() - cached["at"] < PROVISIONAL_SECONDS)
            )
            if fresh:
                return {**cached["result"], "provisional": note if cached["result"].get("provisional") else ""}
            result = build_report(
                data, writer=narrative_writer, describer=evidence_describer,
                signal_strength=strength, coverage=coverage, provisional=note,
            )
            report_cache[company_id] = {"key": key, "result": result, "provisional": bool(note), "at": time.monotonic()}
            if result["collecting"]:
                return result
            saved = read_forecasts()
            likelihood = result["outlook"]["likelihood"]
            saved[result["profileId"]] = {
                **result["forecast"],
                "generatedAt": result["generatedAt"],
                "score": likelihood.get("score"),
                "band": likelihood.get("band"),
                "scoreName": result["scoring"]["name"],
                "provisional": bool(result["provisional"]),
            }
            try:
                forecasts_file.write_text(json.dumps(saved, indent=2))
            except OSError:
                pass
            return result

    def coverage_rows(company_id: str) -> list[dict]:
        """What each source found for the company in its latest collection."""
        checked = jobs.coverage(company_id) if not demo_enabled else None
        if not checked:
            return []
        labels = {source["id"]: source["name"] for source in require_valid_catalog(catalog_file)["sources"]}
        by_source: dict[str, list[dict]] = {}
        for item in checked["sources"]:
            by_source.setdefault(item["sourceId"], []).append(item)
        rows = []
        for source_id, items in by_source.items():
            found = sum(int(item.get("fetched") or 0) for item in items)
            statuses = {item["status"] for item in items}
            if found:
                status = f"{found} {'record' if found == 1 else 'records'} returned"
            elif "ok" in statuses:
                status = "Checked, nothing found"
            elif "failed" in statuses:
                error = next(str(item.get("error") or "") for item in items if item["status"] == "failed")
                status = f"Could not be reached ({error[:80]})" if error else "Could not be reached"
            else:
                status = str(items[0].get("reason") or "Not available for this company")
            rows.append({"sourceId": source_id, "source": labels.get(source_id, source_id), "status": status, "found": found, "checkedAt": checked["checkedAt"]})
        return sorted(rows, key=lambda row: (-row["found"], row["source"]))

    def read_forecasts() -> dict:
        try:
            return json.loads(forecasts_file.read_text())
        except (OSError, ValueError):
            return {}

    def with_forecasts(cards: list[dict], events: list[dict]) -> list[dict]:
        saved = read_forecasts()
        pending = start_forecasts(cards, events, saved)
        return [
            {
                **card, "forecast": saved.get(card["id"]), "forecastPending": card["id"] in pending,
                "collecting": not demo_enabled and jobs.collecting(card["id"]),
                "collectionLabel": None if demo_enabled else jobs.label(card["id"]),
            }
            for card in cards
        ]

    def with_requested(graph: list, cards: list[dict]) -> list[dict]:
        return cards + requested_cards(graph, {card["id"] for card in cards})

    def requested_cards(graph: list, listed: set[str]) -> list[dict]:
        """Every tracked company is listed from the start, with its collection state, before its first records arrive."""
        return [
            {
                "id": company.company_id, "name": company.canonical_name, "industry": company.industry,
                "activityState": jobs.label(company.company_id) or "Not collected yet",
                "latestMeaningfulEvent": None, "activeSourceFamilies": 0, "recentEvents": 0, "rankScore": 0,
                "datasetLabel": "Public records",
            }
            for company in graph
            if company.company_id not in listed
        ]

    # Cards without a forecast (or with one older than the company's newest record) get one
    # written in the background, one report at a time, so nobody has to open each outlook.
    prepare_enabled = (
        prepare_forecasts if prepare_forecasts is not None
        else os.environ.get("SIGNALMAP_PREPARE_FORECASTS", "true").lower() not in {"0", "false", "no"}
    ) and not demo_enabled
    preparing: set[str] = set()
    preparing_lock = threading.Lock()

    def start_forecasts(cards: list[dict], events: list[dict], saved: dict) -> set[str]:
        if not prepare_enabled:
            return set()
        refs = {company.entity_ref: company.company_id for company in registry.graph()}
        newest: dict[str, str] = {}
        for event in events:
            seen = str(event.get("sourceFirstSeenAt") or event.get("officialPublishedAt") or "")
            for entity in event.get("entities", []):
                company_id = refs.get(entity.get("entity_ref"))
                if company_id and seen > newest.get(company_id, ""):
                    newest[company_id] = seen
        todo = []
        for card in cards:
            if jobs.collecting(card["id"]) or not card.get("activeSourceFamilies"):
                continue  # written once its own checks finish (or when it has records)
            forecast = saved.get(card["id"]) or {}
            stale = newest.get(card["id"], "") > str(forecast.get("generatedAt") or "")
            if forecast.get("score") is None or stale or forecast.get("provisional"):
                todo.append(card["id"])
        with preparing_lock:
            todo = [company_id for company_id in todo if company_id not in preparing]
            preparing.update(todo)
            busy = set(preparing)
        if todo:
            threading.Thread(target=write_forecasts, args=(todo,), daemon=True).start()
        return busy

    def write_forecasts(company_ids: list[str]) -> None:
        for company_id in company_ids:
            try:
                try:
                    data = load_investigation(company_id)
                except HTTPException:
                    data = records_only_investigation(company_id)
                if data is not None:
                    locked_report(data, None)
            except Exception:  # a failed forecast is retried on the next page load
                logger.exception("Could not write the forecast for %s", company_id)
            finally:
                with preparing_lock:
                    preparing.discard(company_id)

    def matched_events(store: EvidenceStore) -> list[dict]:
        # Hide records an older collector matched on part of a name (see matches_company).
        graph = registry.graph()
        return [event for event in store.current_events() if matches_company(event, graph)]

    jobs = CollectionJobs(database, registry.merged_path)
    auto_enabled = auto_collect if auto_collect is not None else os.environ.get("SIGNALMAP_AUTO_COLLECT", "true").lower() not in {"0", "false", "no"}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if auto_enabled and not demo_enabled:
            with EvidenceStore(database) as store:
                empty = store.summary()["currentEvents"] == 0
            if empty:
                jobs.start()
        try:
            yield
        finally:
            await jobs.close()

    app = FastAPI(title="SignalMap API", version="0.1.0", lifespan=lifespan)

    @app.get("/collection")
    async def collection_status() -> dict:
        return dict(jobs.state)

    @app.post("/collection", status_code=202)
    async def start_collection(company_id: str | None = None) -> dict:
        if company_id is not None and not registry.get(company_id) is not None:
            raise HTTPException(status_code=404, detail="Unknown company")
        return jobs.start(company_id)

    @app.post("/companies", status_code=201)
    async def add_company(
        name: str = Query(min_length=1, max_length=120),
        domain: Annotated[list[str] | None, Query()] = None,
        industry: str = Query(default="", max_length=60),
    ) -> dict:
        """Find a company by name, or add it, then collect its public records."""
        try:
            company, created = registry.add(name, domain or [], industry)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        collection = None if demo_enabled else jobs.start(company.company_id)
        return {
            "id": company.company_id,
            "name": company.canonical_name,
            "created": created,
            "domains": list(company.domains),
            "collection": collection,
        }

    stale_after_hours = _stale_after_hours()

    @app.get("/health")
    async def health() -> JSONResponse:
        """Liveness plus a real read against the evidence store.

        summary() and source_health() issue actual queries, so a 200 here means
        the SQLite file was opened and read, not merely that the process is up.
        """
        try:
            with EvidenceStore(database) as store:
                payload = {
                    "status": "ok",
                    "mode": "snapshot-ready" if demo_enabled else "live",
                    "database": "reachable",
                    **store.summary(),
                    "sources": store.source_health(),
                }
        except Exception as error:  # noqa: BLE001 - any store failure is unhealthy
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error",
                    "database": "unreachable",
                    "detail": str(error),
                },
            )
        return JSONResponse(payload)

    @app.get("/health/collectors")
    async def collector_health() -> JSONResponse:
        """Last *successful* collection per source, with a staleness verdict.

        Reports rather than decides: a stale source still answers 200 so that
        callers can tell "this source is late" apart from "the API is down".
        The monitoring workflow applies the alerting policy.
        """
        try:
            with EvidenceStore(database) as store:
                latest = {
                    str(row["source_id"]): row for row in store.source_health()
                }
                successes = store.last_successful_runs()
        except Exception as error:  # noqa: BLE001 - any store failure is unhealthy
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error",
                    "database": "unreachable",
                    "detail": str(error),
                },
            )

        now = datetime.now(timezone.utc)
        collectors = []
        for source_id in sorted(set(latest) | set(successes)):
            last_success = successes.get(source_id)
            hours = _hours_since(last_success, now)
            row = latest.get(source_id, {})
            collectors.append(
                {
                    "sourceId": source_id,
                    "lastSuccessAt": last_success,
                    "hoursSinceSuccess": None if hours is None else round(hours, 2),
                    "lastRunAt": row.get("finished_at"),
                    "lastRunStatus": row.get("status"),
                    "lastError": row.get("error"),
                    "stale": hours is None or hours > stale_after_hours,
                }
            )

        stale_sources = [item["sourceId"] for item in collectors if item["stale"]]
        if not collectors:
            status = "no-data"
        elif stale_sources:
            status = "stale"
        else:
            status = "ok"
        return JSONResponse(
            {
                "status": status,
                "staleAfterHours": stale_after_hours,
                "checkedAt": now.isoformat().replace("+00:00", "Z"),
                "staleSources": stale_sources,
                "collectors": collectors,
            }
        )

    @app.get("/snapshot/overview")
    @app.get("/demo/overview", include_in_schema=False)
    async def demo_overview() -> dict:
        if not demo_enabled:
            raise HTTPException(
                status_code=404, detail="Public snapshot mode is disabled"
            )
        investigation = build_demo_investigation()
        return {
            "mode": investigation["mode"],
            "datasetLabel": investigation["datasetLabel"],
            "signals": [
                {
                    "company": investigation["company"],
                    "whatChanged": "Three public changes appeared within 30 days.",
                    "possibleMeaning": investigation["interpretation"]["title"],
                    "evidence": [
                        event["analysis"]["sourceLabel"]
                        for event in investigation["events"]
                    ],
                    "status": "Possible upcoming activity",
                }
            ],
        }

    @app.get("/snapshot/discoveries", include_in_schema=False)
    @app.get("/discoveries")
    async def discoveries() -> dict:
        if demo_enabled:
            return {**discovery_snapshot(), "deepCompanies": deep_companies()}
        with EvidenceStore(database) as store:
            events = matched_events(store)
        graph = registry.graph()
        catalog = {
            source["id"]: source
            for source in require_valid_catalog(catalog_file)["sources"]
        }
        rankings = rank_discoveries(events, catalog)
        cards = company_cards(graph, rankings)
        return {
            "mode": "live",
            "universe": {"canonicalCompanies": len(graph), "registryMakeNames": None},
            "rankings": rankings,
            "companies": with_forecasts(with_requested(graph, cards + quiet_company_cards(graph, events, {card["id"] for card in cards})), events),
            "deepCompanies": deep_companies(),
        }

    @app.get("/snapshot/companies", include_in_schema=False)
    @app.get("/companies")
    @app.get("/demo/companies", include_in_schema=False)
    async def companies() -> dict:
        if demo_enabled:
            items = discovery_snapshot()["companies"]
        else:
            with EvidenceStore(database) as store:
                events = matched_events(store)
            graph = registry.graph()
            catalog = {source["id"]: source for source in require_valid_catalog(catalog_file)["sources"]}
            items = company_cards(graph, rank_discoveries(events, catalog))
            items += quiet_company_cards(graph, events, {item["id"] for item in items})
            items = with_requested(graph, items)
            items = with_forecasts(items, events)
        return {
            "mode": "snapshot" if demo_enabled else "live",
            "datasetLabel": "Cached public snapshot" if demo_enabled else "Live evidence store",
            "count": len(items),
            "companies": items,
        }

    @app.get("/snapshot/companies/{company_id}/investigation", include_in_schema=False)
    @app.get("/companies/{company_id}/investigation")
    @app.get("/demo/companies/{company_id}/investigation", include_in_schema=False)
    async def investigation(company_id: str) -> dict:
        return load_investigation(company_id)

    @app.get("/companies/{company_id}/report", response_model=None)
    async def report(
        company_id: str, format: str = Query("json", pattern="^(json|markdown|html|pdf|docx)$")
    ) -> dict | HTMLResponse | PlainTextResponse | Response:
        try:
            data = load_investigation(company_id)
        except HTTPException:
            # No grouped signal yet: report on whatever records exist for the company.
            data = records_only_investigation(company_id)
            if data is None:
                raise
        strength = None
        if demo_enabled and "signalStrength" not in data:
            # The cached snapshot keeps its score in the discovery ranking.
            strength = next(
                (item.get("signalStrength") for item in discovery_snapshot()["rankings"]
                 if item["entityRef"].split(":")[-1] == company_id),
                None,
            )
        result = await run_in_threadpool(locked_report, data, strength)
        filename = f"signalmap-{company_id}-report"
        if format == "html":
            return HTMLResponse(to_html(result), headers={"Content-Disposition": f'inline; filename="{filename}.html"'})
        if format in DOCUMENT_TYPES:
            body = (to_pdf if format == "pdf" else to_docx)(result)
            return Response(
                body,
                media_type=DOCUMENT_TYPES[format],
                headers={"Content-Disposition": f'attachment; filename="{filename}.{format}"'},
            )
        if format == "markdown":
            return PlainTextResponse(
                to_markdown(result),
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{filename}.md"'},
            )
        return result

    def records_only_investigation(company_id: str) -> dict | None:
        company = registry.get(company_id)
        if company is None:
            return None
        events = []
        if not demo_enabled:
            with EvidenceStore(database) as store:
                events = [
                    event for event in matched_events(store)
                    if any(entity.get("entity_ref") == company.entity_ref for entity in event.get("entities", []))
                ]
        catalog = require_valid_catalog(catalog_file)["sources"]
        return records_investigation(
            {"id": company.company_id, "name": company.canonical_name, "industry": company.industry},
            events,
            source_labels={source["id"]: source["name"] for source in catalog},
            noise_decision=event_noise_decision,
            mode="snapshot" if demo_enabled else "live",
        )

    def load_investigation(company_id: str) -> dict:
        if demo_enabled:
            if company_id != "general-motors":
                raise HTTPException(status_code=404, detail="Company signal not found")
            return build_demo_investigation()
        graph = registry.graph()
        company = next((item for item in graph if item.company_id == company_id), None)
        if company is None:
            raise HTTPException(status_code=404, detail="Company signal not found")
        with EvidenceStore(database) as store:
            events = matched_events(store)
        catalog = {source["id"]: source for source in require_valid_catalog(catalog_file)["sources"]}
        result = build_live_investigation(company, events, catalog)
        if result is None:
            raise HTTPException(status_code=404, detail="Company signal not found")
        return result

    @app.get("/snapshot/sources", include_in_schema=False)
    @app.get("/signal-sources")
    @app.get("/demo/sources", include_in_schema=False)
    async def automotive_sources() -> dict:
        catalog = require_valid_catalog(catalog_file)
        if demo_enabled:
            items = demo_sources()
        else:
            with EvidenceStore(database) as store:
                events = matched_events(store)
            catalog_by_id = {source["id"]: source for source in catalog["sources"]}
            visible_event_ids = {
                event_id for ranking in rank_discoveries(events, catalog_by_id)
                for event_id in ranking["eventIds"]
            }
            used_ids = {
                event["sourceId"] for event in events if event["eventId"] in visible_event_ids
            }
            items = [
                {
                    "id": source["id"],
                    "label": "SEC company filings" if source["id"] == "us_sec_proxy" else source["name"],
                    "description": _source_description(source),
                    "status": "Used in current signals",
                }
                for source in catalog["sources"] if source["id"] in used_ids
            ]
        return {
            "mode": "snapshot" if demo_enabled else "live",
            "datasetLabel": "Public records used in current signals",
            "count": len(items),
            "sources": items,
        }

    @app.post("/companies/{company_id}/refresh")
    async def refresh_company(company_id: str) -> dict:
        await start_collection(company_id)
        await asyncio.shield(jobs.task)
        return jobs.state.get("result", {"results": [], "status": "failed"})

    @app.post("/discoveries/refresh")
    async def refresh_discoveries() -> dict:
        await start_collection()
        await asyncio.shield(jobs.task)
        return jobs.state.get("result", {"results": [], "status": "failed"})

    @app.post("/maintenance/prune")
    async def prune_observations(days: int = Query(default=365, ge=1, le=3650)) -> dict:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat().replace("+00:00", "Z")
        with EvidenceStore(database) as store:
            removed = store.prune_before(cutoff)
            return {"removed": removed, "cutoff": cutoff, "remaining": store.summary()}

    @app.get("/sources")
    async def sources(early_only: bool = Query(default=False)) -> dict:
        catalog = require_valid_catalog(catalog_file)
        selected = catalog["sources"]
        if early_only:
            selected = [source for source in selected if source["preactivityEligible"]]
        return {"count": len(selected), "sources": selected}

    @app.get("/coverage")
    async def coverage() -> dict:
        return {"deepCompanies": deep_companies(), "broadUniverse": len(registry.graph()), "retention": {"evidenceDays": 365, "minimumBaselineDays": 90}}

    @app.get("/timelines/{entity_ref:path}")
    async def timeline(
        entity_ref: str, company_name: str = Query(min_length=1)
    ) -> dict:
        catalog = require_valid_catalog(catalog_file)
        by_id = {source["id"]: source for source in catalog["sources"]}
        with EvidenceStore(database) as store:
            result = build_timeline(
                matched_events(store),
                by_id,
                entity_ref=entity_ref,
                company_name=company_name,
            )
        if not result["events"]:
            raise HTTPException(
                status_code=404, detail="No public records found for this company"
            )
        return result

    return app


def quiet_company_cards(graph: list, events: list[dict], listed: set[str]) -> list[dict]:
    """Companies with collected records but no grouped signal still get a row.

    Without this a company disappears from the list as soon as its records stop
    passing the signal threshold (for example after wrong name matches are hidden).
    """
    cards = []
    for company in graph:
        if company.company_id in listed:
            continue
        own = [event for event in events if any(entity.get("entity_ref") == company.entity_ref for entity in event.get("entities", []))]
        if not own:
            continue
        sources = {str(event.get("provenance", {}).get("independenceGroup") or event["sourceId"]) for event in own}
        cards.append({
            "id": company.company_id,
            "name": company.canonical_name,
            "industry": company.industry,
            "activityState": "No grouped signal yet",
            "latestMeaningfulEvent": max(str(event["officialPublishedAt"]) for event in own),
            "activeSourceFamilies": len(sources),
            "recentEvents": 0,
            "rankScore": 0,
            "datasetLabel": "Public records",
        })
    return sorted(cards, key=lambda card: card["name"])

def _stale_after_hours() -> float:
    """Hours without a successful run before a source counts as stale."""
    try:
        return float(os.environ.get("SIGNALMAP_STALE_AFTER_HOURS", "24"))
    except ValueError:
        return 24.0


def _hours_since(timestamp: str | None, now: datetime) -> float | None:
    """Hours between an ISO-8601 store timestamp and now, or None if unusable."""
    if not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return (now - parsed).total_seconds() / 3600


def _source_description(source: dict) -> str:
    descriptions = {
        "global_certificate_transparency": "Shows when a web certificate was created for a company-linked domain. This may mean that a web service is being prepared, but it does not prove the service has launched.",
        "global_domain_rdap": "Shows public details about a domain name and when it was registered. It does not prove how the domain will be used.",
        "us_fcc_experimental": "Shows wireless testing approved by the FCC. Approval confirms that testing is covered, but does not prove a product or launch plan exists.",
        "us_nhtsa_vpic": "Shows vehicle information listed by the US road-safety regulator. A listing does not prove a launch date or final vehicle details.",
        "us_federal_register": "Shows notices, applications and decisions published by US government agencies. A notice is not automatically a company announcement.",
        "us_sec_proxy": "Shows company filings published by the US securities regulator. A filing confirms what the company disclosed, but not what will happen next.",
        "us_sec_registration": "Shows securities registration filings published by the US regulator. A filing does not prove that an offer will go ahead.",
        "sector_clinical_trials": "Shows studies listed on ClinicalTrials.gov with the company named as the lead sponsor. A listing does not prove the study will succeed or become a product.",
    }
    return descriptions.get(
        str(source.get("id")),
        "Shows a fact from a public record. One record cannot prove a wider company plan by itself.",
    )


app = create_app()
