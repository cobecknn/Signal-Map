"""Orchestration for the real General Motors automotive source set."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from typing import Any

from .adapters import (
    CertificateTransparencyAdapter,
    ClinicalTrialsGovAdapter,
    FccGlobalGrantsAdapter,
    FederalRegisterAdapter,
    NhtsaModelsAdapter,
    SecFilingAdapter,
    WebsiteRegistrationAdapter,
)
from .company_graph import CompanyEntity, load_automotive_graph
from .http import JsonHttpClient
from .pipeline import run_adapter
from .store import EvidenceStore

SEC_CIKS = {
    "general-motors": "1467858", "ford": "37996", "toyota": "1094517",
    "tesla": "1318605", "rivian": "1874178", "lucid": "1811210",
    "microsoft": "789019", "nvidia": "1045810", "amazon": "1018724",
    "pfizer": "78003", "bhp": "811809", "nextera-energy": "753308",
}

# The SEC's public list of filers, used to find the CIK of a company added by name.
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
LEGAL_SUFFIXES = frozenset({"the", "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "sa", "ag", "nv", "se", "de"})


def find_sec_cik(company: CompanyEntity, listing: Any) -> str | None:
    """Find a company's SEC filer number by its name in the SEC's list, or None when it is not there."""
    wanted = {_core_name(name) for name in (company.canonical_name, *company.legal_names)} - {""}
    rows = listing.values() if isinstance(listing, Mapping) else []
    for row in rows:
        if isinstance(row, Mapping) and _core_name(str(row.get("title") or "")) in wanted:
            return str(row.get("cik_str") or "") or None
    return None


def _sec_listing(http: JsonHttpClient) -> Any:
    try:
        return http.get_json(SEC_TICKERS_URL)
    except (OSError, TypeError, ValueError):
        return {}


def _core_name(name: str) -> str:
    return " ".join(word for word in re.findall(r"[a-z0-9]+", name.casefold()) if word not in LEGAL_SUFFIXES)


def collect_general_motors(database: str | Path) -> dict[str, Any]:
    """Use the same configured source plan as broad collection."""
    return collect_automotive_universe(database, company_ids=["general-motors"])


def collect_automotive_universe(
    database: str | Path,
    *,
    graph_path: str | Path = Path(__file__).parents[3] / "config/automotive-universe.json",
    model_year: int | None = None,
    company_ids: Collection[str] | None = None,
    http: JsonHttpClient | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    stop: Event | None = None,
) -> dict[str, Any]:
    """Collect public feeds across the configured cross-industry company graph."""
    graph = load_automotive_graph(graph_path)
    if company_ids is not None:
        selected_ids = set(company_ids)
        graph = [company for company in graph if company.company_id in selected_ids]
    model_year = model_year or datetime.now(timezone.utc).year + 1
    fcc = FccGlobalGrantsAdapter(graph, http=http)
    # A company refresh must not advance the feed cursor for other companies.
    fcc.checkpoint_key = f"{fcc.source_id}:companies:{','.join(sorted(company.company_id for company in graph))}"
    adapters = [(None, fcc)]
    sec_listing: Any = None
    # Sources that cannot cover a company are reported, so the outlook can say which ones.
    not_covered: list[dict[str, Any]] = []
    for company in graph:
        lanes = []
        for make in company.nhtsa_makes:
            lanes.append(NhtsaModelsAdapter(make, model_year, entity_ref=company.entity_ref, http=http))
        if not company.nhtsa_makes:
            not_covered.append({"companyId": company.company_id, "sourceId": "us_nhtsa_vpic", "status": "not available", "reason": "No NHTSA vehicle make is known for this company"})
        for domain in company.domains:
            lanes.append(CertificateTransparencyAdapter(domain, entity_ref=company.entity_ref, http=http))
            lanes.append(WebsiteRegistrationAdapter(domain, entity_ref=company.entity_ref, http=http))
        if not company.domains:
            for source_id in ("global_certificate_transparency", "global_domain_rdap"):
                not_covered.append({"companyId": company.company_id, "sourceId": source_id, "status": "not available", "reason": "No website was given for this company"})
        lanes.append(FederalRegisterAdapter(company.canonical_name, entity_ref=company.entity_ref, http=http))
        cik = SEC_CIKS.get(company.company_id)
        if cik is None:
            sec_listing = _sec_listing(http or JsonHttpClient()) if sec_listing is None else sec_listing
            cik = find_sec_cik(company, sec_listing)
        if cik:
            for source_id, forms in (
                ("us_sec_registration", ("S-1", "S-1/A", "F-1", "F-1/A")),
                # 6-K is the current report of companies based outside the US (for example Toyota).
                ("us_sec_proxy", ("8-K", "8-K/A", "6-K", "PREM14A", "DEFM14A", "DEF 14A", "SC TO-T", "SC 14D9")),
            ):
                lanes.append(SecFilingAdapter(
                    cik=cik, company_name=company.canonical_name, forms=forms,
                    source_id=source_id, entity_ref=company.entity_ref, http=http,
                ))
        else:
            for source_id in ("us_sec_registration", "us_sec_proxy"):
                not_covered.append({"companyId": company.company_id, "sourceId": source_id, "status": "not available", "reason": "No SEC filer was found under this company name"})
        if company.industry == "Pharmaceuticals":
            sponsor = company.brands[0] if company.brands else company.canonical_name
            lanes.append(ClinicalTrialsGovAdapter(sponsor, entity_ref=company.entity_ref, http=http))
        adapters.extend((company.company_id, adapter) for adapter in lanes)

    lanes_left = {company.company_id: 0 for company in graph}
    for company_id, _ in adapters:
        if company_id is not None:
            lanes_left[company_id] += 1
    results: list[dict[str, Any]] = []
    with EvidenceStore(database) as store:
        for company_id, adapter in adapters:
            if stop is not None and stop.is_set():
                break
            if on_progress:
                on_progress({"completed": len(results), "total": len(adapters), "companyId": company_id, "sourceId": adapter.source_id})
            result = _collect(adapter, store)
            results.append({**result, "companyId": company_id})
            if company_id is not None:
                lanes_left[company_id] -= 1
                if lanes_left[company_id] == 0 and on_progress:
                    # This company's own checks are done; its outlook can be written now.
                    on_progress({
                        "completed": len(results), "total": len(adapters), "finishedCompany": company_id,
                        "companyResults": [
                            *(item for item in results if item["companyId"] == company_id),
                            *(item for item in not_covered if item["companyId"] == company_id),
                        ],
                    })
        cutoff = (datetime.now(timezone.utc) - timedelta(days=365)).isoformat().replace("+00:00", "Z")
        pruned = store.prune_before(cutoff)
        failed = sum(result["status"] == "failed" for result in results)
        return {
            "mode": "live",
            "scope": "cross-industry-universe" if company_ids is None else "selected-companies",
            "status": "failed" if not results or failed == len(results) else "partial" if failed else "ok",
            "canonicalCompanies": len(graph),
            "results": results,
            "notCovered": not_covered,
            "retention": {"days": 365, "oldObservationsRemoved": pruned},
            "store": store.summary(),
            "sourceHealth": store.source_health(),
        }


def _collect(adapter, store: EvidenceStore) -> dict[str, Any]:
    try:
        result = run_adapter(adapter, store)
        return {"sourceId": result.source_id, "status": "ok", "fetched": result.fetched, "new": result.new, "changed": result.changed, "duplicates": result.duplicates}
    except (OSError, TypeError, ValueError) as error:
        return {"sourceId": adapter.source_id, "status": "failed", "error": str(error)}
