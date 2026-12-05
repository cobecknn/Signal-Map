"""Reproducible investigation built from a cached snapshot of real public records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .company_graph import load_automotive_graph
from .discovery import company_cards, rank_discoveries
from .evidence import EntityLink, ObservedClaim, PublicEvent, content_hash
from .evidence_correlation import correlate_public_events
from .interpretation import interpret_cluster

ROOT = Path(__file__).parents[3]
FIXTURE = (
    ROOT / "tests" / "fixtures" / "automotive" / "general_motors_public_snapshot.json"
)
UNIVERSE = ROOT / "config" / "automotive-universe.json"
FILTER_VERSION = "automotive-noise-rules-1.0.0"
BASELINE_VERSION = "company-history-1.0.0"
CORRELATION_VERSION = "independent-source-window-1.0.0"


SOURCE_PRESENTATION = {
    "us_fcc_experimental": {
        "label": "Wireless regulatory records",
        "technicalLabel": "FCC Experimental Licensing",
        "description": (
            "Shows temporary or experimental wireless testing. A record confirms that testing was "
            "requested, but does not prove a product or launch plan exists."
        ),
        "independenceGroup": "wireless_regulator",
        "status": "Live collector available · cached public snapshot loaded",
    },
    "us_nhtsa_vpic": {
        "label": "Vehicle information records",
        "technicalLabel": "NHTSA manufacturer / vPIC data",
        "description": (
            "Shows vehicle information listed by the US road-safety regulator. A listing does not "
            "prove a launch date or final vehicle details."
        ),
        "independenceGroup": "vehicle_regulator",
        "status": "Live collector available · cached public snapshot loaded",
    },
    "global_certificate_transparency": {
        "label": "Public web certificate records",
        "technicalLabel": "Certificate Transparency",
        "description": (
            "Shows when a web certificate was created for a company-linked domain. This does not "
            "prove that a web service has launched."
        ),
        "independenceGroup": "internet_certificate",
        "status": "Live collector available · cached public snapshot loaded",
    },
}


def load_demo_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text())


def demo_public_events() -> list[dict[str, Any]]:
    fixture = load_demo_fixture()
    company = fixture["company"]
    output: list[dict[str, Any]] = []
    for record in fixture["events"]:
        raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        source = SOURCE_PRESENTATION[record["sourceId"]]
        event = PublicEvent(
            source_id=record["sourceId"],
            source_record_id=record["sourceRecordId"],
            source_record_url=record["sourceRecordUrl"],
            source_first_seen_at=record["sourceFirstSeenAt"],
            official_published_at=record["officialPublishedAt"],
            event_type=record["eventType"],
            time_class="precondition",
            obligation_class=(
                "technical_precondition"
                if record["sourceId"] == "global_certificate_transparency"
                else "statutory_precondition"
            ),
            title=record["title"],
            summary=record["summary"],
            raw_content_hash=content_hash(raw),
            fetched_at=record["sourceFirstSeenAt"],
            parser_version="automotive-public-snapshot-parser-1.0.0",
            entities=(
                EntityLink(
                    observed_name=company["name"],
                    role="company"
                    if record["sourceId"] != "us_fcc_experimental"
                    else "applicant",
                    entity_ref=company["entityRef"],
                    match_method="stable_identifier",
                    match_confidence=1.0,
                    stable_id=company["profileId"],
                    evidence=("Configured manufacturer alias or domain",),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    text=record["observedClaim"],
                    source_fields=tuple(record["sourceFields"]),
                ),
            ),
            captured_fields=record["capturedFields"],
            locations=tuple(record["locations"]),
            topics=tuple(record["topics"]),
            source_terms_version="demo-review-2026-08-26",
            independence_group=source["independenceGroup"],
        ).to_dict()
        event["analysis"] = {
            "classification": "observed",
            "retentionReasons": record["retentionReasons"],
            "filterVersion": FILTER_VERSION,
            "baselineVersion": BASELINE_VERSION,
            "sourceLabel": record["sourceLabel"],
            "technicalLabel": record["technicalLabel"],
            "evidenceLabel": "Original public record",
            "collectionMode": "cached-public-snapshot",
        }
        output.append(event)
    return output


def build_demo_investigation() -> dict[str, Any]:
    fixture = load_demo_fixture()
    events = demo_public_events()
    catalog = {
        source_id: {
            "tier": "A" if source_id == "global_certificate_transparency" else "B",
            **presentation,
        }
        for source_id, presentation in SOURCE_PRESENTATION.items()
    }
    clusters = correlate_public_events(events, catalog, window_days=31)
    cluster = clusters[0].to_dict()
    checked = len(events) + sum(bucket["count"] for bucket in fixture["noiseBuckets"])
    current = fixture["history"][-1]["count"]
    historical_counts = [point["count"] for point in fixture["history"][:-1]]
    window_days = 30
    interpretation = interpret_cluster(events, baseline={"typicalLabel": "Usually 0–1 changes a month", "currentLabel": f"{current} recent changes"}, reasons=[
        "Same company", f"Appeared within {window_days} days", "Three different public sources"
    ])
    return {
        "mode": "snapshot",
        "datasetLabel": "Cached public snapshot",
        "datasetVersion": fixture["datasetVersion"],
        "company": fixture["company"],
        "headline": "General Motors: possible upcoming activity",
        "summary": (
            "Three public sources recorded changes involving General Motors within 30 days. "
            "They may be unrelated, so SignalMap has not treated them as one project."
        ),
        "baseline": {
            "history": fixture["history"],
            "typicalLabel": "Usually 0–1 changes a month",
            "currentLabel": f"{current} recent changes",
            "historicalAverage": round(
                sum(historical_counts) / len(historical_counts), 1
            ),
            "explanation": (
                "More activity does not prove anything by itself. SignalMap also checks "
                "whether the records cover the same subject."
            ),
            "version": BASELINE_VERSION,
        },
        "events": events,
        "correlation": {
            **cluster,
            "version": CORRELATION_VERSION,
            "windowDays": window_days,
            "reasons": [
                "Matched to General Motors by a known name, manufacturer number or web domain",
                f"Appeared within {window_days} days",
                "Found in three different public sources",
                "The records cover similar vehicle technology",
                "Repeated records from the same source count only once",
            ],
        },
        "interpretation": {
            "classification": "inferred",
            "title": interpretation["primaryHypothesis"].replace("Possible vehicle activity", "Possible vehicle-technology and product-readiness activity"),
            "label": "Possible explanation — not a confirmed company announcement",
            "summary": (
                interpretation["reasoning"],
            ),
            "notClaimed": [
                "A product name",
                "A release date",
                "That all three records describe one project",
                "Anything beyond the public records shown here",
            ],
            "reasoningMode": interpretation["mode"],
            "evidenceIds": interpretation["evidenceIds"],
            "alternatives": interpretation.get("alternatives", []),
        },
        "filtering": {
            "checked": checked,
            "filtered": checked - len(events),
            "retained": len(events),
            "buckets": fixture["noiseBuckets"],
            "version": FILTER_VERSION,
        },
        "collection": fixture["collection"],
        "disclaimer": (
            "This investigation uses public FCC, NHTSA and Certificate Transparency records collected "
            "on 26 August 2026. SignalMap grouped the records and listed possible explanations, but the "
            "company has not confirmed them."
        ),
    }


def demo_companies() -> list[dict[str, Any]]:
    investigation = build_demo_investigation()
    return [
        {
            "id": investigation["company"]["id"],
            "name": investigation["company"]["name"],
            "industry": investigation["company"]["industry"],
            "activityState": "Unusual activity",
            "latestMeaningfulEvent": investigation["events"][-1]["subject"]["title"],
            "activeSourceFamilies": len(investigation["correlation"]["sourceIds"]),
            "datasetLabel": investigation["datasetLabel"],
            "lastCollectedAt": investigation["collection"]["sources"][0]["collectedAt"],
        }
    ]


def demo_sources() -> list[dict[str, Any]]:
    return [
        {
            "id": source_id,
            "label": details["label"],
            "description": details["description"],
            "status": "Used in the current signal",
        }
        for source_id, details in SOURCE_PRESENTATION.items()
    ]


def discovery_snapshot() -> dict[str, Any]:
    investigation = build_demo_investigation()
    catalog = {
        source_id: {
            "tier": "A" if source_id == "global_certificate_transparency" else "B"
        }
        for source_id in SOURCE_PRESENTATION
    }
    graph = load_automotive_graph(UNIVERSE)
    rankings = rank_discoveries(investigation["events"], catalog, window_days=30)
    return {
        "mode": "snapshot",
        "datasetLabel": investigation["datasetLabel"],
        "universe": {
            "canonicalCompanies": len(graph),
            "registrySource": "https://vpic.nhtsa.dot.gov/api/vehicles/GetAllMakes?format=json",
            "registryMakeNames": 12348,
            "note": "The registry is broad; canonical parent and brand links are only created when configured aliases or domains match.",
        },
        "rankings": rankings,
        "companies": company_cards(graph, rankings),
    }
