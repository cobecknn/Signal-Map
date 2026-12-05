"""Adapters for the first broad public record examples."""

from __future__ import annotations

import json
import re
import time
from base64 import b64encode
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any
from urllib.parse import urlencode, urljoin
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from ..evidence import EntityLink, ObservedClaim, PublicEvent
from ..http import JsonHttpClient
from ..pipeline import SourceBatch, SourceRecord

Parser = Callable[[SourceRecord, str, str], PublicEvent]


class SavedRecordsAdapter:
    """Run a source parser against cached records for tests and demos."""

    def __init__(
        self, source_id: str, records: Sequence[Mapping[str, Any]], parser: Parser
    ) -> None:
        self.source_id = source_id
        self.records = records
        self.parser = parser

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        start = int(checkpoint or 0)
        records = tuple(
            SourceRecord(str(_first(item, "source_record_id", "id", "record_id")), item)
            for item in self.records[start:]
        )
        return SourceBatch(records, str(len(self.records)))

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        return self.parser(record, raw_hash, fetched_at)


class FederalRegisterAdapter:
    source_id = "us_federal_register"

    def __init__(
        self,
        company_name: str,
        *,
        entity_ref: str,
        http: JsonHttpClient | None = None,
        page_size: int = 100,
    ) -> None:
        self.company_name = company_name
        self.entity_ref = entity_ref
        self.checkpoint_key = f"{self.source_id}:{entity_ref}"
        self.http = http or JsonHttpClient()
        self.page_size = min(max(page_size, 1), 1000)

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        params = {
            "per_page": str(self.page_size),
            "order": "oldest",
            "conditions[term]": f'"{self.company_name}"',
        }
        if checkpoint:
            params["conditions[publication_date][gte]"] = checkpoint[:10]
        else:
            # First collection: the newest documents of the last year (older ones are not kept),
            # not the oldest ones, which for a large company date back decades.
            params["order"] = "newest"
            params["conditions[publication_date][gte]"] = (datetime.now(timezone.utc) - timedelta(days=365)).date().isoformat()
        result = self.http.get_json(
            f"https://www.federalregister.gov/api/v1/documents.json?{urlencode(params)}"
        )
        if result == []:
            return SourceBatch((), checkpoint)
        if not isinstance(result, Mapping) or not isinstance(
            result.get("results"), list
        ):
            raise TypeError("Federal Register response must contain a results list")
        matching = [item for item in result["results"] if self._contains_company(item)]
        records = tuple(
            SourceRecord(str(_required(item, "document_number")), item)
            for item in matching
        )
        dates = [
            str(item.get("publication_date"))
            for item in matching
            if item.get("publication_date")
        ]
        next_cursor = max(dates) if dates else checkpoint
        return SourceBatch(records, next_cursor)

    def _contains_company(self, item: Mapping[str, Any]) -> bool:
        text = " ".join(str(item.get(field) or "") for field in ("title", "abstract"))
        return self.company_name.casefold() in text.casefold()

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        title = str(_required(item, "title"))
        published = _date_timestamp(_required(item, "publication_date"))
        agencies = [
            str(agency.get("name"))
            for agency in item.get("agencies") or []
            if agency.get("name")
        ]
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(_required(item, "html_url")),
            source_first_seen_at=fetched_at,
            official_published_at=published,
            event_type="federal_notice_published",
            time_class="predecision",
            obligation_class="regulatory_predecision_publication",
            title=title,
            summary=str(item.get("abstract") or title),
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="federal-register-v1",
            entities=(
                EntityLink(
                    observed_name=self.company_name,
                    role="company",
                    entity_ref=self.entity_ref,
                    match_method="known_alias",
                    match_confidence=0.8,
                    evidence=("exact name in title or abstract",),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    f"The Federal Register published: {title}",
                    ("title", "publication_date"),
                ),
            ),
            captured_fields={
                "documentNumber": record.record_id,
                "documentType": item.get("type"),
                "agencies": agencies,
            },
            topics=tuple(agencies),
            independence_group="us_federal_notice",
        )


class NswPlanningLiveAdapter:
    source_id = "au_nsw_online_da"
    endpoint = "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineDA"

    def __init__(
        self,
        *,
        http: JsonHttpClient | None = None,
        page_size: int = 100,
        max_pages: int = 5,
        lookback_days: int = 30,
    ) -> None:
        self.http = http or JsonHttpClient()
        self.page_size = min(max(page_size, 1), 1000)
        self.max_pages = min(max(max_pages, 1), 20)
        self.lookback_days = max(lookback_days, 1)

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        start_date = (
            checkpoint[:10]
            if checkpoint
            else (datetime.now(timezone.utc) - timedelta(days=self.lookback_days))
            .date()
            .isoformat()
        )
        filters = {"filters": {"ApplicationLastUpdatedFrom": start_date}}
        records: list[SourceRecord] = []
        newest = checkpoint
        for page in range(1, self.max_pages + 1):
            result = self.http.get_json(
                self.endpoint,
                headers={
                    "PageSize": str(self.page_size),
                    "PageNumber": str(page),
                    "Filters": json.dumps(filters, separators=(",", ":")),
                },
            )
            if not isinstance(result, Mapping) or not isinstance(
                result.get("Application"), list
            ):
                raise TypeError(
                    "NSW Planning response must contain an Application list"
                )
            for item in result["Application"]:
                record_id = str(_required(item, "PlanningPortalApplicationNumber"))
                records.append(SourceRecord(record_id, item))
                updated = item.get("DateLastUpdated")
                if updated and (newest is None or str(updated) > newest):
                    newest = str(updated)
            if page >= int(result.get("TotalPages") or page):
                break
        return SourceBatch(tuple(records), newest)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        published_field = next(
            (
                field
                for field in ("LodgementDate", "SubmissionDate", "DateLastUpdated")
                if item.get(field)
            ),
            None,
        )
        if published_field is None:
            raise ValueError("NSW planning record has no usable public date")
        council = str((item.get("Council") or {}).get("CouncilName") or "NSW council")
        types = [
            str(value.get("DevelopmentType"))
            for value in item.get("DevelopmentType") or []
            if value.get("DevelopmentType")
        ]
        locations = [
            str(value.get("FullAddress"))
            for value in item.get("Location") or []
            if value.get("FullAddress")
        ]
        title = ", ".join(types) or "Development application"
        summary = f"The NSW feed lists {record.record_id} for {title}."
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=(
                "https://www.planningportal.nsw.gov.au/opendata/dataset/online-da-data-api"
            ),
            source_first_seen_at=fetched_at,
            official_published_at=_date_timestamp(item[published_field]),
            official_updated_at=_date_timestamp(str(item["DateLastUpdated"]))
            if item.get("DateLastUpdated")
            else None,
            event_type="development_application_lodged"
            if published_field == "LodgementDate"
            else "development_application_published",
            time_class="predecision",
            obligation_class="regulatory_predecision_publication",
            title=title,
            summary=summary,
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="nsw-planning-live-v1",
            entities=(
                EntityLink(
                    observed_name=council,
                    role="authority",
                    entity_ref=f"au-nsw-council:{_slug(council)}",
                    match_method="exact_name_and_place",
                    match_confidence=0.9,
                    evidence=("Council.CouncilName",),
                ),
            ),
            observed_claims=(
                ObservedClaim(
                    summary,
                    (
                        "PlanningPortalApplicationNumber",
                        published_field,
                        "DevelopmentType",
                    ),
                ),
            ),
            captured_fields={
                "status": item.get("ApplicationStatus"),
                "cost": item.get("CostOfDevelopment"),
                "councilApplicationNumber": item.get("CouncilApplicationNumber"),
                "dateBasis": published_field,
            },
            locations=tuple(locations),
            topics=tuple(types),
            independence_group="au_nsw_planning",
        )


class AusTenderRssAdapter:
    """Collect official opportunity metadata without copying ATM descriptions."""

    source_id = "au_austender_opportunities"
    endpoint = "https://www.tenders.gov.au/public_data/rss/rss.xml"

    def __init__(
        self,
        *,
        http: JsonHttpClient | None = None,
        max_records: int = 500,
        detail_records: int = 0,
        detail_delay_seconds: float = 0.25,
    ) -> None:
        self.http = http or JsonHttpClient()
        self.max_records = min(max(max_records, 1), 1000)
        self.detail_records = min(max(detail_records, 0), 100)
        self.detail_delay_seconds = max(detail_delay_seconds, 0)

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        xml = self.http.get_text(
            self.endpoint,
            headers=self._feed_request_headers(),
        )
        root = ElementTree.fromstring(xml)
        payloads: list[dict[str, Any]] = []
        newest = checkpoint
        for item in root.findall("./channel/item"):
            link = _xml_text(item, "link")
            guid = _xml_text(item, "guid")
            title = _xml_text(item, "title")
            published = parsedate_to_datetime(_xml_text(item, "pubDate"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            published_at = (
                published.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            )
            if checkpoint and published_at <= checkpoint:
                continue
            record_id = (guid or link).rstrip("/").rsplit("/", 1)[-1]
            payloads.append(
                {
                    "source_record_id": record_id,
                    "title": title,
                    "url": link,
                    "published_at": published_at,
                }
            )
            if newest is None or published_at > newest:
                newest = published_at
            if len(payloads) >= self.max_records:
                break
        payloads.sort(key=lambda value: str(value["published_at"]), reverse=True)
        for index, payload in enumerate(payloads[: self.detail_records]):
            if index and self.detail_delay_seconds:
                time.sleep(self.detail_delay_seconds)
            detail = self.http.get_text(
                str(payload["url"]), headers=self._detail_request_headers()
            )
            payload.update(_austender_detail(detail))
        records = tuple(
            SourceRecord(str(payload["source_record_id"]), payload)
            for payload in payloads
        )
        return SourceBatch(records, newest)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        title = str(_required(item, "title"))
        buyer = str(item.get("buyer_name") or "AusTender buyer not named in RSS")
        summary = f"{buyer} published the opportunity {title}."
        buyer_ref = (
            f"unresolved:{_slug(buyer)}"
            if item.get("buyer_name")
            else "unresolved:austender-publisher"
        )
        locations = tuple(
            part.strip()
            for part in str(item.get("locations") or "").split(",")
            if part.strip()
        )
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(_required(item, "url")),
            source_first_seen_at=fetched_at,
            official_published_at=str(_required(item, "published_at")),
            planned_or_effective_at=str(item["close_at"])
            if item.get("close_at")
            else None,
            event_type="procurement_opportunity_published",
            time_class="precondition",
            obligation_class="statutory_precondition",
            title=title,
            summary=summary,
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="austender-rss-v1",
            entities=(
                EntityLink(
                    observed_name=buyer,
                    role="buyer" if item.get("buyer_name") else "authority",
                    entity_ref=buyer_ref,
                    evidence=("atmAgencyName",)
                    if item.get("buyer_name")
                    else ("RSS channel",),
                ),
            ),
            observed_claims=(ObservedClaim(summary, ("title", "published_at", "url")),),
            captured_fields={
                "status": "open_at_fetch",
                "atmType": item.get("atm_type"),
                "categoryCode": item.get("category_code"),
            },
            locations=locations,
            topics=tuple(
                value
                for value in (
                    "Australian Government procurement",
                    item.get("category_title"),
                )
                if value
            ),
            source_terms_version="data.gov.au CC BY 3.0 dataset checked 2026-08-19",
            independence_group="au_procurement",
        )

    @staticmethod
    def _feed_request_headers() -> dict[str, str]:
        return {
            "Accept": "application/rss+xml,application/xml,text/xml;q=0.9,*/*;q=0.8",
            "User-Agent": AusTenderRssAdapter._user_agent(),
        }

    @staticmethod
    def _detail_request_headers() -> dict[str, str]:
        return {
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "User-Agent": AusTenderRssAdapter._user_agent(),
        }

    @staticmethod
    def _user_agent() -> str:
        return (
            "Mozilla/5.0 (compatible; SignalMap/0.1; "
            "contact: signalmap@example.invalid)"
        )


class AcccAcquisitionsLiveAdapter:
    """Collect notified acquisitions from the public ACCC register listing."""

    source_id = "au_accc_acquisitions"
    endpoint = (
        "https://www.accc.gov.au/public-registers/"
        "acquisitions-and-mergers-registers/acquisitions-register"
    )

    def __init__(
        self,
        *,
        http: JsonHttpClient | None = None,
        max_pages: int = 3,
        page_delay_seconds: float = 0.5,
    ) -> None:
        self.http = http or JsonHttpClient()
        self.max_pages = min(max(max_pages, 1), 10)
        self.page_delay_seconds = max(page_delay_seconds, 0)

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        records: list[SourceRecord] = []
        newest = checkpoint
        for page_number in range(self.max_pages):
            if page_number and self.page_delay_seconds:
                time.sleep(self.page_delay_seconds)
            url = (
                self.endpoint
                if page_number == 0
                else f"{self.endpoint}?page={page_number}"
            )
            page = self.http.get_text(url, headers=self._request_headers())
            rows = _accc_register_rows(page)
            if not rows:
                raise ValueError("ACCC acquisitions register returned no records")
            oldest_on_page: str | None = None
            for payload in rows:
                if payload.get("acquisition_type") != "Notification":
                    continue
                effective_at = str(_required(payload, "effective_at"))
                oldest_on_page = (
                    effective_at
                    if oldest_on_page is None or effective_at < oldest_on_page
                    else oldest_on_page
                )
                if checkpoint and effective_at < checkpoint:
                    continue
                record_id = str(_required(payload, "case_number"))
                records.append(SourceRecord(record_id, payload))
                if newest is None or effective_at > newest:
                    newest = effective_at
            if checkpoint and oldest_on_page and oldest_on_page < checkpoint:
                break
            if 'rel="next"' not in page:
                break
        return SourceBatch(tuple(records), newest)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        title = str(_required(item, "title"))
        status = str(_required(item, "status"))
        acquirers = tuple(str(value) for value in item.get("acquirer_names") or [])
        targets = tuple(str(value) for value in item.get("target_names") or [])
        if not acquirers or not targets:
            raise ValueError(
                "ACCC notification needs explicit acquirer and target names"
            )
        summary = f"The ACCC register lists {title} with status {status}."
        entities = tuple(
            EntityLink(
                observed_name=name,
                role=role,
                entity_ref=f"unresolved:{_slug(name)}",
                evidence=(source_field,),
            )
            for role, names, source_field in (
                ("acquirer", acquirers, "Acquirer(s)"),
                ("target", targets, "Target(s) or vendor(s)"),
            )
            for name in names
        )
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=str(_required(item, "url")),
            source_first_seen_at=fetched_at,
            official_published_at=str(_required(item, "effective_at")),
            event_type="acquisition_notification_published",
            time_class="precondition",
            obligation_class="statutory_precondition",
            title=title,
            summary=summary,
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="accc-register-live-v1",
            entities=entities,
            observed_claims=(
                ObservedClaim(
                    summary,
                    (
                        "title",
                        "case_number",
                        "effective_at",
                        "status",
                        "acquirer_names",
                        "target_names",
                    ),
                ),
            ),
            captured_fields={
                "caseNumber": record.record_id,
                "status": status,
                "stage": item.get("stage"),
                "type": item.get("acquisition_type"),
            },
            topics=("merger control notification",),
            source_terms_version="ACCC CC BY 4.0 page checked 2026-08-19",
            independence_group="au_merger_control",
        )

    @staticmethod
    def _request_headers() -> dict[str, str]:
        return {
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "User-Agent": (
                "Mozilla/5.0 (compatible; SignalMap/0.1; "
                "contact: signalmap@example.invalid)"
            ),
        }


class CompaniesHouseLiveAdapter:
    source_id = "uk_companies_house"

    def __init__(
        self,
        company_name: str,
        *,
        api_key: str,
        http: JsonHttpClient | None = None,
        page_size: int = 50,
    ) -> None:
        if not api_key:
            raise ValueError("Companies House needs a free API key")
        self.company_name = company_name
        self.api_key = api_key
        self.http = http or JsonHttpClient()
        self.page_size = min(max(page_size, 1), 100)

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        start = int(checkpoint or 0)
        params = urlencode(
            {
                "q": self.company_name,
                "items_per_page": self.page_size,
                "start_index": start,
            }
        )
        token = b64encode(f"{self.api_key}:".encode()).decode()
        result = self.http.get_json(
            f"https://api.company-information.service.gov.uk/search/companies?{params}",
            headers={"Authorization": f"Basic {token}"},
        )
        if not isinstance(result, Mapping) or not isinstance(result.get("items"), list):
            raise TypeError("Companies House response must contain an items list")
        exact = [
            _company_search_record(item)
            for item in result["items"]
            if str(item.get("title") or "").casefold() == self.company_name.casefold()
        ]
        records = tuple(SourceRecord(item["company_number"], item) for item in exact)
        total = int(result.get("total_results") or 0)
        next_cursor = (
            str(start + self.page_size)
            if start + self.page_size < total
            else str(total)
        )
        return SourceBatch(records, next_cursor)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        return _parse_company(record, raw_hash, fetched_at)


class SecFilingAdapter:
    """Collect selected SEC registration, proxy and current-report filings."""

    def __init__(
        self,
        *,
        cik: str,
        company_name: str,
        forms: Sequence[str],
        source_id: str,
        entity_ref: str | None = None,
        http: JsonHttpClient | None = None,
    ) -> None:
        digits = "".join(character for character in cik if character.isdigit())
        if not digits:
            raise ValueError("SEC CIK must contain digits")
        if source_id not in {"us_sec_registration", "us_sec_proxy"}:
            raise ValueError("unsupported SEC source")
        self.cik = digits.zfill(10)
        self.company_name = company_name
        self.forms = set(forms)
        self.source_id = source_id
        self.entity_ref = entity_ref or f"us-cik:{self.cik}"
        self.checkpoint_key = f"{source_id}:{self.entity_ref}:{self.cik}:{','.join(sorted(self.forms))}"
        self.http = http or JsonHttpClient()

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        result = self.http.get_json(
            f"https://data.sec.gov/submissions/CIK{self.cik}.json"
        )
        recent = (
            result.get("filings", {}).get("recent", {})
            if isinstance(result, Mapping)
            else {}
        )
        accessions = recent.get("accessionNumber") or []
        records: list[SourceRecord] = []
        for index, accession in enumerate(accessions):
            form = str((recent.get("form") or [])[index])
            filed_at = str((recent.get("filingDate") or [])[index])
            if form not in self.forms or (checkpoint and filed_at < checkpoint):
                continue
            primary = str((recent.get("primaryDocument") or [])[index])
            accession_text = str(accession)
            archive_cik = str(int(self.cik))
            record = {
                "source_record_id": accession_text,
                "cik": self.cik,
                "company_name": self.company_name,
                "form": form,
                "filed_at": filed_at,
                "primary_document": primary,
                "url": (
                    f"https://www.sec.gov/Archives/edgar/data/{archive_cik}/"
                    f"{accession_text.replace('-', '')}/{primary}"
                ),
            }
            records.append(SourceRecord(accession_text, record))
        dates = [str(record.payload["filed_at"]) for record in records]
        return SourceBatch(tuple(records), max(dates) if dates else checkpoint)

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        form = str(item["form"])
        offering = self.source_id == "us_sec_registration"
        current_report = form in {"8-K", "8-K/A"}
        return _event(
            source_id=self.source_id,
            record=record,
            url=str(item["url"]),
            published=str(item["filed_at"]),
            event_type=(
                "company_current_report_filed" if current_report
                else "securities_registration_filed" if offering
                else "proxy_material_filed"
            ),
            time_class="post_event" if current_report else "precondition" if offering else "predecision",
            obligation_class="post_event_mandatory" if current_report else "statutory_precondition",
            title=f"{self.company_name} filed {form}",
            summary=f"The SEC lists a {form} filing by {self.company_name}.",
            raw_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="sec-filings-v1",
            entities=(
                EntityLink(
                    observed_name=self.company_name,
                    role="issuer",
                    entity_ref=self.entity_ref,
                    match_method="stable_identifier",
                    match_confidence=1,
                    stable_id=self.cik,
                    evidence=("cik",),
                ),
            ),
            claim=f"The SEC lists a {form} filing by {self.company_name}.",
            claim_fields=("cik", "form", "filed_at"),
            fields={"cik": self.cik, "form": form},
            topics=("company disclosure",) if current_report else ("public offering",) if offering else ("shareholder vote",),
            independence_group="us_sec_filing",
        )


class CompanyRegisterAdapter(SavedRecordsAdapter):
    def __init__(self, records: Sequence[Mapping[str, Any]]) -> None:
        super().__init__("uk_companies_house", records, _parse_company)


class PlanningApplicationAdapter(SavedRecordsAdapter):
    def __init__(self, records: Sequence[Mapping[str, Any]]) -> None:
        super().__init__("au_nsw_online_da", records, _parse_planning)


class ProcurementOpportunityAdapter(SavedRecordsAdapter):
    def __init__(self, records: Sequence[Mapping[str, Any]]) -> None:
        super().__init__("au_austender_opportunities", records, _parse_procurement)


class AcquisitionRegisterAdapter(SavedRecordsAdapter):
    def __init__(self, records: Sequence[Mapping[str, Any]]) -> None:
        super().__init__("au_accc_acquisitions", records, _parse_acquisition)


class CertificateLogAdapter(SavedRecordsAdapter):
    def __init__(
        self, records: Sequence[Mapping[str, Any]], *, entity_ref: str
    ) -> None:
        self.entity_ref = entity_ref
        super().__init__("global_certificate_transparency", records, self._parse)

    def _parse(
        self, record: SourceRecord, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        item = record.payload
        domain = str(_required(item, "domain"))
        return _event(
            source_id=self.source_id,
            record=record,
            url=str(_required(item, "url")),
            published=str(_required(item, "logged_at")),
            event_type="certificate_logged",
            time_class="precondition",
            obligation_class="technical_precondition",
            title=f"Certificate logged for {domain}",
            summary=f"A public certificate log recorded {domain}.",
            raw_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="certificate-log-v1",
            entities=(
                EntityLink(
                    observed_name=str(item.get("company_name") or domain),
                    role="company",
                    entity_ref=self.entity_ref,
                    match_method="domain_link",
                    match_confidence=float(item.get("match_confidence", 0.7)),
                    evidence=(domain,),
                ),
            ),
            claim=f"A public certificate log recorded {domain}.",
            claim_fields=("domain", "logged_at"),
            fields={"domain": domain, "issuer": item.get("issuer")},
            topics=tuple(str(item.get("topic") or "").split()),
            independence_group="internet_certificate",
        )


def _parse_company(record: SourceRecord, raw_hash: str, fetched_at: str) -> PublicEvent:
    item = record.payload
    number = str(_required(item, "company_number"))
    name = str(_required(item, "company_name"))
    created = str(_required(item, "date_of_creation"))
    return _event(
        source_id="uk_companies_house",
        record=record,
        url=str(_required(item, "url")),
        published=created,
        event_type="company_registered",
        time_class="precondition",
        obligation_class="statutory_precondition",
        title=f"{name} was registered",
        summary=f"Companies House lists {name} under company number {number}.",
        raw_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version="companies-house-v1",
        entities=(
            EntityLink(
                observed_name=name,
                role="company",
                entity_ref=f"gb-company:{number}",
                match_method="stable_identifier",
                match_confidence=1,
                stable_id=number,
                evidence=("company_number",),
            ),
        ),
        claim=f"Companies House lists {name} under company number {number}.",
        claim_fields=("company_name", "company_number", "date_of_creation"),
        fields={"companyNumber": number, "status": item.get("company_status")},
        topics=("company registration",),
        independence_group="legal_identity",
    )


def _company_search_record(item: Mapping[str, Any]) -> dict[str, Any]:
    number = str(_required(item, "company_number"))
    return {
        "source_record_id": number,
        "company_number": number,
        "company_name": str(_required(item, "title")),
        "date_of_creation": str(_required(item, "date_of_creation")),
        "company_status": item.get("company_status"),
        "url": f"https://find-and-update.company-information.service.gov.uk/company/{number}",
    }


def _parse_planning(
    record: SourceRecord, raw_hash: str, fetched_at: str
) -> PublicEvent:
    item = record.payload
    applicant = str(_required(item, "applicant_name"))
    description = str(_required(item, "description"))
    return _event(
        source_id="au_nsw_online_da",
        record=record,
        url=str(_required(item, "url")),
        published=str(_required(item, "lodged_at")),
        event_type="development_application_lodged",
        time_class="predecision",
        obligation_class="regulatory_predecision_publication",
        title=description,
        summary=f"{applicant} lodged a development application for {description}.",
        raw_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version="nsw-planning-v1",
        entities=(_entity_from_item(item, applicant, "applicant"),),
        claim=f"{applicant} lodged a development application for {description}.",
        claim_fields=("applicant_name", "description", "lodged_at"),
        fields={
            "status": item.get("status"),
            "estimatedCost": item.get("estimated_cost"),
        },
        locations=(str(item.get("address")),) if item.get("address") else (),
        topics=_topics(item),
        independence_group="au_nsw_planning",
    )


def _parse_procurement(
    record: SourceRecord, raw_hash: str, fetched_at: str
) -> PublicEvent:
    item = record.payload
    buyer = str(_required(item, "buyer_name"))
    title = str(_required(item, "title"))
    return _event(
        source_id="au_austender_opportunities",
        record=record,
        url=str(_required(item, "url")),
        published=str(_required(item, "published_at")),
        planned=str(item.get("close_at")) if item.get("close_at") else None,
        event_type="procurement_opportunity_published",
        time_class="precondition",
        obligation_class="statutory_precondition",
        title=title,
        summary=f"{buyer} published a buying opportunity for {title}.",
        raw_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version="austender-v1",
        entities=(_entity_from_item(item, buyer, "buyer"),),
        claim=f"{buyer} published a buying opportunity for {title}.",
        claim_fields=("buyer_name", "title", "published_at"),
        fields={"status": item.get("status"), "closeAt": item.get("close_at")},
        topics=_topics(item),
        independence_group="au_procurement",
    )


def _parse_acquisition(
    record: SourceRecord, raw_hash: str, fetched_at: str
) -> PublicEvent:
    item = record.payload
    acquirer = str(_required(item, "acquirer_name"))
    target = str(_required(item, "target_name"))
    entities = (
        _entity_from_item(item, acquirer, "acquirer", prefix="acquirer"),
        _entity_from_item(item, target, "target", prefix="target"),
    )
    return _event(
        source_id="au_accc_acquisitions",
        record=record,
        url=str(_required(item, "url")),
        published=str(_required(item, "published_at")),
        planned=str(item.get("decision_due_at"))
        if item.get("decision_due_at")
        else None,
        event_type="acquisition_notification_published",
        time_class="precondition",
        obligation_class="statutory_precondition",
        title=f"Proposed purchase of {target} by {acquirer}",
        summary=f"The ACCC register lists a proposed purchase of {target} by {acquirer}.",
        raw_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version="accc-acquisitions-v1",
        entities=entities,
        claim=f"The ACCC register lists a proposed purchase of {target} by {acquirer}.",
        claim_fields=("acquirer_name", "target_name", "published_at", "status"),
        fields={
            "status": item.get("status"),
            "decisionDueAt": item.get("decision_due_at"),
        },
        topics=_topics(item),
        independence_group="au_merger_control",
    )


def _event(
    *,
    source_id: str,
    record: SourceRecord,
    url: str,
    published: str,
    event_type: str,
    time_class: str,
    obligation_class: str,
    title: str,
    summary: str,
    raw_hash: str,
    fetched_at: str,
    parser_version: str,
    entities: tuple[EntityLink, ...],
    claim: str,
    claim_fields: tuple[str, ...],
    fields: Mapping[str, Any],
    independence_group: str,
    planned: str | None = None,
    locations: tuple[str, ...] = (),
    topics: tuple[str, ...] = (),
) -> PublicEvent:
    return PublicEvent(
        source_id=source_id,
        source_record_id=record.record_id,
        source_record_url=url,
        source_first_seen_at=fetched_at,
        official_published_at=_date_timestamp(published),
        planned_or_effective_at=_date_timestamp(planned) if planned else None,
        event_type=event_type,
        time_class=time_class,
        obligation_class=obligation_class,
        title=title,
        summary=summary,
        raw_content_hash=raw_hash,
        fetched_at=fetched_at,
        parser_version=parser_version,
        entities=entities,
        observed_claims=(ObservedClaim(claim, claim_fields),),
        captured_fields=fields,
        locations=locations,
        topics=tuple(topic for topic in topics if topic),
        independence_group=independence_group,
    )


def _entity_from_item(
    item: Mapping[str, Any], name: str, role: str, *, prefix: str = "company"
) -> EntityLink:
    stable_id = item.get(f"{prefix}_id")
    if stable_id:
        return EntityLink(
            observed_name=name,
            role=role,
            entity_ref=str(stable_id),
            match_method="stable_identifier",
            match_confidence=1,
            stable_id=str(stable_id),
            evidence=(f"{prefix}_id",),
        )
    slug = "-".join(name.casefold().split())
    return EntityLink(observed_name=name, role=role, entity_ref=f"unresolved:{slug}")


def _topics(item: Mapping[str, Any]) -> tuple[str, ...]:
    value = item.get("topics") or []
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(",") if part.strip())
    return tuple(str(part) for part in value)


def _date_timestamp(value: Any) -> str:
    text = str(value)
    if "T" not in text:
        return f"{text}T00:00:00Z"
    return text


def _required(item: Mapping[str, Any], field: str) -> Any:
    value = item.get(field)
    if value is None or value == "":
        raise ValueError(f"public record is missing {field}")
    return value


def _first(item: Mapping[str, Any], *fields: str) -> Any:
    for field in fields:
        if item.get(field) not in (None, ""):
            return item[field]
    raise ValueError(f"public record needs one of: {', '.join(fields)}")


def _slug(value: str) -> str:
    return "-".join(part for part in value.casefold().replace("/", " ").split() if part)


def _xml_text(item: ElementTree.Element, field: str) -> str:
    value = item.findtext(field)
    if value is None or not value.strip():
        raise ValueError(f"AusTender RSS item is missing {field}")
    return value.strip()


def _austender_detail(page: str) -> dict[str, Any]:
    fields = {
        "buyer_name": _javascript_string(page, "atmAgencyName"),
        "category_code": _javascript_string(page, "atmCategoryCode"),
        "category_title": _javascript_string(page, "atmCategoryTitle"),
        "atm_type": _javascript_string(page, "atmType"),
        "locations": _javascript_string(page, "atmLocationState"),
    }
    close_text = _html_label_value(page, "CloseDate")
    close_match = re.search(
        r"\b(\d{1,2}-[A-Za-z]{3}-\d{4}\s+\d{1,2}:\d{2}\s+[ap]m)\b",
        close_text,
        re.IGNORECASE,
    )
    if close_match:
        local = datetime.strptime(close_match.group(1), "%d-%b-%Y %I:%M %p").replace(
            tzinfo=ZoneInfo("Australia/Sydney")
        )
        fields["close_at"] = (
            local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        )
    return {key: value for key, value in fields.items() if value}


def _javascript_string(page: str, field: str) -> str | None:
    match = re.search(rf"'{re.escape(field)}'\s*:\s*'((?:\\.|[^'])*)'", page)
    if not match:
        return None
    return unescape(match.group(1).replace("\\'", "'").replace("\\\\", "\\"))


def _html_label_value(page: str, label: str) -> str:
    match = re.search(
        rf'for="{re.escape(label)}".*?<div[^>]*>(.*?)</div>',
        page,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return ""
    without_tags = re.sub(r"<[^>]+>", " ", match.group(1))
    return " ".join(unescape(without_tags).split())


def _accc_register_rows(page: str) -> list[dict[str, Any]]:
    blocks = re.findall(
        r'<div class="views-row">(.*?)(?=<div class="views-row">|'
        r'<div class="acquisition-bottom-pagination">)',
        page,
        re.DOTALL,
    )
    records: list[dict[str, Any]] = []
    for block in blocks:
        link_match = re.search(
            r'<a href="([^"]*acquisitions-register/[^"]+)">.*?<h3>(.*?)</h3>',
            block,
            re.DOTALL,
        )
        time_match = re.search(r'<time datetime="([^"]+)"', block)
        if not link_match or not time_match:
            continue
        acquirers = _accc_names_between(block, "Acquirer(s)", "Target(s) or vendor(s)")
        targets = _accc_names_between(block, "Target(s) or vendor(s)", "ANZSIC code(s)")
        records.append(
            {
                "title": _plain_text(link_match.group(2)),
                "url": urljoin(
                    AcccAcquisitionsLiveAdapter.endpoint, link_match.group(1)
                ),
                "status": _accc_field_value(block, "Acquisition status"),
                "acquisition_type": _accc_field_value(block, "Type"),
                "case_number": _accc_field_value(block, "Case number"),
                "stage": _accc_field_value(block, "Stage"),
                "effective_at": time_match.group(1),
                "acquirer_names": acquirers,
                "target_names": targets,
            }
        )
    return records


def _accc_field_value(block: str, label: str) -> str:
    match = re.search(
        rf'<h3 class="field__label">\s*{re.escape(label)}\s*</h3>\s*'
        r'<div class="field__item">(.*?)</div>',
        block,
        re.DOTALL,
    )
    return _plain_text(match.group(1)) if match else ""


def _accc_names_between(block: str, start: str, end: str) -> list[str]:
    section = re.search(
        rf'<h3 class="field__label">\s*{re.escape(start)}\s*</h3>(.*?)'
        rf'<h3 class="field__label">\s*{re.escape(end)}\s*</h3>',
        block,
        re.DOTALL,
    )
    if not section:
        return []
    return [
        _plain_text(value)
        for value in re.findall(
            r'<span class="field_acccgov_name">(.*?)</span>',
            section.group(1),
            re.DOTALL,
        )
        if _plain_text(value)
    ]


def _plain_text(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())
