"""Live, read-only adapters for the automotive investigation sources."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode
from xml.etree import ElementTree

from ..company_graph import CompanyEntity, resolve_name
from ..evidence import EntityLink, ObservedClaim, PublicEvent
from ..http import JsonHttpClient
from ..pipeline import SourceBatch, SourceRecord

GM_ENTITY = "us-manufacturer:general-motors"


class NhtsaMakeRegistry:
    """Read the broad NHTSA make registry used to seed company discovery."""

    endpoint = "https://vpic.nhtsa.dot.gov/api/vehicles/GetAllMakes?format=json"

    def __init__(self, *, http: JsonHttpClient | None = None) -> None:
        self.http = http or JsonHttpClient()

    def fetch(self) -> tuple[Mapping[str, Any], ...]:
        result = self.http.get_json(self.endpoint)
        if not isinstance(result, Mapping) or not isinstance(result.get("Results"), list):
            raise TypeError("NHTSA make registry response must contain a Results list")
        return tuple(item for item in result["Results"] if isinstance(item, Mapping))


class FccExperimentalGrantsAdapter:
    """Read the FCC Experimental Licensing System's public new-grants feed."""

    source_id = "us_fcc_experimental"
    endpoint = "https://apps.fcc.gov/oetcf/els/rss/NewGrants.cfm"

    def __init__(
        self,
        company_aliases: Sequence[str],
        *,
        entity_ref: str = GM_ENTITY,
        http: JsonHttpClient | None = None,
        graph: Sequence[CompanyEntity] = (),
    ) -> None:
        self.aliases = tuple(alias.casefold() for alias in company_aliases)
        self.entity_ref = entity_ref
        self.checkpoint_key = f"{self.source_id}:{entity_ref}"
        self.graph = tuple(graph)
        # FCC currently rejects browser-like identifiers but serves its public RSS
        # feed to curl-compatible clients. Keep SignalMap named in the request.
        self.http = http or JsonHttpClient(user_agent="curl/8.14.1 SignalMap/0.1")

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        root = ElementTree.fromstring(self.http.get_text(self.endpoint))
        records: list[SourceRecord] = []
        newest = checkpoint
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            description = (item.findtext("description") or "").strip()
            if self.aliases and not any(alias in description.casefold() for alias in self.aliases):
                continue
            published = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
            published_at = (
                published.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            )
            if checkpoint and published_at <= checkpoint:
                continue
            file_match = re.search(r"File Number:\s*([^,]+)", title)
            call_match = re.search(r"Callsign:\s*(\S+)", title)
            grant_match = re.search(
                r"grant was issued on ([0-9/]+) to (.*?), experiment type:\s*(.*)$",
                description,
                re.IGNORECASE,
            )
            if not file_match or not grant_match:
                continue
            file_number = file_match.group(1).strip()
            payload = {
                "file_number": file_number,
                "callsign": call_match.group(1) if call_match else None,
                "applicant": grant_match.group(2).strip(),
                "experiment_type": grant_match.group(3).strip(),
                "grant_date": grant_match.group(1),
                "published_at": published_at,
                "description": description,
                "url": f"https://apps.fcc.gov/oetcf/els/reports/GetApplicationInfo.cfm?id_file_num={file_number}",
            }
            records.append(SourceRecord(file_number, payload))
            newest = max(newest or published_at, published_at)
        return SourceBatch(tuple(records), newest)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        applicant = str(item["applicant"])
        experiment = str(item["experiment_type"])
        company = resolve_name(applicant, list(self.graph)) if self.graph else None
        if self.graph and company is None:
            raise ValueError("FCC applicant could not be resolved to the company graph")
        resolved_ref = company.entity_ref if company else self.entity_ref
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(item["url"]),
            source_first_seen_at=fetched_at,
            official_published_at=str(item["published_at"]),
            event_type="experimental_wireless_grant_issued",
            time_class="precondition",
            obligation_class="regulatory_predecision_publication",
            title=f"Experimental wireless grant: {experiment}",
            summary=f"The FCC feed lists a grant to {applicant} for {experiment}.",
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="fcc-els-rss-v1",
            entities=(
                EntityLink(
                    applicant,
                    "applicant",
                    resolved_ref,
                    "known_alias",
                    0.95,
                    evidence=("applicant",),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    f"The FCC lists experimental grant {record.record_id} for {experiment} to {applicant}.",
                    ("file_number", "applicant", "experiment_type", "grant_date"),
                ),
            ),
            captured_fields={
                "file number": record.record_id,
                "callsign": item.get("callsign"),
                "applicant": applicant,
                "experiment type": experiment,
                "grant date": item["grant_date"],
            },
            topics=("wireless testing", experiment.casefold()),
            source_terms_version="fcc-public-rss-2026-08",
            independence_group="wireless_regulator",
        )


class FccGlobalGrantsAdapter(FccExperimentalGrantsAdapter):
    """Fetch the FCC feed once, retaining applicants resolved to the graph."""

    def __init__(self, graph: Sequence[CompanyEntity], *, http: JsonHttpClient | None = None) -> None:
        super().__init__((), http=http, graph=graph)
        self.checkpoint_key = f"{self.source_id}:global"

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        batch = super().fetch(checkpoint)
        return SourceBatch(tuple(record for record in batch.records if resolve_name(str(record.payload.get("applicant", "")), list(self.graph))), batch.next_cursor)


class NhtsaModelsAdapter:
    """Read NHTSA vPIC model-year data and emit one stable record per model."""

    source_id = "us_nhtsa_vpic"

    def __init__(
        self,
        make: str,
        model_year: int,
        *,
        entity_ref: str = GM_ENTITY,
        http: JsonHttpClient | None = None,
    ) -> None:
        self.make, self.model_year, self.entity_ref = make, model_year, entity_ref
        self.checkpoint_key = f"{self.source_id}:{entity_ref}:{make.casefold()}"
        self.http = http or JsonHttpClient()
        self.endpoint = (
            "https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMakeYear/"
            f"make/{make}/modelyear/{model_year}?format=json"
        )

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        result = self.http.get_json(self.endpoint)
        if not isinstance(result, Mapping) or not isinstance(
            result.get("Results"), list
        ):
            raise TypeError("NHTSA vPIC response must contain a Results list")
        unique: dict[str, Mapping[str, Any]] = {}
        for item in result["Results"]:
            # vPIC matches the make by substring ("FORD" also returns "STANFORD CUSTOMS").
            if str(item.get("Make_Name", "")).casefold() != self.make.casefold():
                continue
            key = f"{self.model_year}:{item['Make_ID']}:{item['Model_ID']}"
            unique[key] = {**item, "Model_Year": self.model_year, "url": self.endpoint}
        return SourceBatch(
            tuple(SourceRecord(key, value) for key, value in unique.items()),
            str(self.model_year),
        )

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        make, model = str(item["Make_Name"]), str(item["Model_Name"])
        year = int(item["Model_Year"])
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(item["url"]),
            source_first_seen_at=fetched_at,
            official_published_at=fetched_at,
            event_type="vehicle_model_information_observed",
            time_class="simultaneous_or_unknown",
            obligation_class="automatic_operational_trace",
            title=f"{year} {make.title()} {model} listed",
            summary=f"NHTSA's vPIC response lists {model} for {make}, model year {year}.",
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="nhtsa-vpic-models-v1",
            entities=(
                EntityLink(
                    make,
                    "company",
                    self.entity_ref,
                    "known_alias",
                    0.9,
                    evidence=("Make_ID", "Make_Name"),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    f"NHTSA vPIC returned {model} for {make}, model year {year}.",
                    ("Make_ID", "Make_Name", "Model_ID", "Model_Name", "Model_Year"),
                ),
            ),
            captured_fields={
                "make ID": item["Make_ID"],
                "make": make,
                "model ID": item["Model_ID"],
                "model": model,
                "model year": year,
            },
            topics=("vehicle information", model.casefold()),
            source_terms_version="nhtsa-vpic-public-api-2026-08",
            independence_group="vehicle_regulator",
        )


class CertificateTransparencyAdapter:
    """Read public CT issuances through Cert Spotter's unauthenticated API."""

    source_id = "global_certificate_transparency"

    def __init__(
        self,
        domain: str,
        *,
        entity_ref: str = GM_ENTITY,
        after: str | None = None,
        http: JsonHttpClient | None = None,
    ) -> None:
        self.domain, self.entity_ref, self.after = domain, entity_ref, after
        self.checkpoint_key = f"{self.source_id}:{entity_ref}:{domain.casefold()}"
        self.http = http or JsonHttpClient(timeout=30)

    def _endpoint(self, after: str | None = None) -> str:
        params = {
            "domain": self.domain,
            "include_subdomains": "true",
            "expand": ["dns_names", "issuer"],
            "match_wildcards": "true",
        }
        query = urlencode(params, doseq=True)
        cursor = after or self.after
        return f"https://api.certspotter.com/v1/issuances?{query}" + (
            f"&after={cursor}" if cursor else ""
        )

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        endpoint = self._endpoint(checkpoint)
        result = self.http.get_json(endpoint)
        if not isinstance(result, list):
            raise TypeError("Cert Spotter response must be a list")
        records = tuple(
            SourceRecord(str(item["id"]), {**item, "query_url": endpoint})
            for item in result
        )
        cursor = str(result[-1]["id"]) if result else checkpoint
        return SourceBatch(records, cursor)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        names = tuple(str(name) for name in item.get("dns_names") or [])
        issuer = item.get("issuer") or {}
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(item["query_url"]),
            source_first_seen_at=fetched_at,
            official_published_at=str(item["not_before"]),
            event_type="certificate_issuance_observed",
            time_class="precondition",
            obligation_class="technical_precondition",
            title=f"Certificate issued for {names[0] if names else self.domain}",
            summary=f"A public certificate record contains {len(names)} DNS name{'s' if len(names) != 1 else ''} linked to {self.domain}.",
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="certspotter-ct-v1",
            entities=(
                EntityLink(
                    self.domain,
                    "company",
                    self.entity_ref,
                    "domain_link",
                    0.85,
                    evidence=(self.domain,),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    f"Public certificate issuance {record.record_id} contains: {', '.join(names)}.",
                    ("id", "dns_names", "not_before", "issuer"),
                ),
            ),
            captured_fields={
                "issuance ID": record.record_id,
                "DNS names": list(names),
                "not before": item["not_before"],
                "not after": item.get("not_after"),
                "issuer": issuer.get("friendly_name") or issuer.get("name"),
                "certificate SHA-256": item.get("cert_sha256"),
            },
            topics=("public web service", "connected vehicle services"),
            source_terms_version="certspotter-api-2026-08",
            independence_group="internet_certificate",
        )


class WebsiteRegistrationAdapter:
    """Observe public domain-registration events through RDAP.

    RDAP is deliberately kept separate from certificate issuance: a newly
    registered domain and a newly issued TLS certificate are distinct public
    observations that can be correlated without treating either as proof of a
    product launch.
    """

    source_id = "global_domain_rdap"

    def __init__(self, domain: str, *, entity_ref: str = GM_ENTITY, http: JsonHttpClient | None = None) -> None:
        self.domain, self.entity_ref = domain, entity_ref
        self.checkpoint_key = f"{self.source_id}:{entity_ref}:{domain.casefold()}"
        self.http = http or JsonHttpClient(timeout=30)
        self.endpoint = f"https://rdap.org/domain/{domain}"

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        response = self.http.get_json(self.endpoint)
        if not isinstance(response, Mapping):
            raise TypeError("RDAP response must be an object")
        return SourceBatch((SourceRecord(f"domain:{self.domain}", response),), checkpoint)

    def parse(self, record: SourceRecord, *, raw_hash: str, fetched_at: str) -> PublicEvent:
        item = record.payload
        registration = next((event.get("eventDate") for event in item.get("events") or [] if event.get("eventAction") == "registration" and event.get("eventDate")), None)
        if not registration:
            raise ValueError("RDAP response has no registration event")
        domain = str(item.get("ldhName") or self.domain).lower()
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=self.endpoint,
            source_first_seen_at=fetched_at,
            official_published_at=str(registration),
            event_type="domain_registration_observed",
            time_class="precondition",
            obligation_class="technical_precondition",
            title=f"Domain registration record for {domain}",
            summary=f"Public RDAP data records the registration of {domain}.",
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="rdap-domain-v1",
            entities=(EntityLink(domain, "company", self.entity_ref, "domain_link", 0.8, evidence=("ldhName",)),),
            observed_claims=(ObservedClaim(f"RDAP records domain {domain} as registered on {registration}.", ("ldhName", "events")),),
            captured_fields={"domain": domain, "registration date": registration, "status": item.get("status"), "nameservers": [str(ns.get("ldhName")) for ns in item.get("nameservers") or [] if ns.get("ldhName")]},
            topics=("website registration", "domain infrastructure"),
            independence_group="domain_registration",
        )
