"""Live ClinicalTrials.gov records for identified life-science companies."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlencode

from ..evidence import EntityLink, ObservedClaim, PublicEvent
from ..http import JsonHttpClient
from ..pipeline import SourceBatch, SourceRecord


class ClinicalTrialsGovAdapter:
    source_id = "sector_clinical_trials"

    def __init__(
        self, sponsor_name: str, *, entity_ref: str,
        http: JsonHttpClient | None = None, page_size: int = 100,
    ) -> None:
        self.sponsor_name = sponsor_name
        self.entity_ref = entity_ref
        self.http = http or JsonHttpClient(timeout=30)
        self.page_size = min(max(page_size, 1), 1000)
        self.checkpoint_key = f"{self.source_id}:{entity_ref}"

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        query = urlencode({
            "query.spons": self.sponsor_name,
            "format": "json",
            "pageSize": self.page_size,
            "sort": "StudyFirstPostDate:desc",
        })
        result = self.http.get_json(f"https://clinicaltrials.gov/api/v2/studies?{query}")
        if not isinstance(result, Mapping) or not isinstance(result.get("studies"), list):
            raise TypeError("ClinicalTrials.gov response must contain a studies list")
        records: list[SourceRecord] = []
        newest = checkpoint
        for study in result["studies"]:
            protocol = study.get("protocolSection", {})
            identification = protocol.get("identificationModule", {})
            sponsor = protocol.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})
            status = protocol.get("statusModule", {})
            sponsor_value = str(sponsor.get("name") or "")
            posted = str(status.get("studyFirstPostDateStruct", {}).get("date") or "")
            if sponsor_value.casefold() != self.sponsor_name.casefold() or not posted:
                continue
            if checkpoint and posted <= checkpoint[:10]:
                continue
            nct_id = str(identification.get("nctId") or "")
            if not nct_id:
                continue
            records.append(SourceRecord(nct_id, {
                "nct_id": nct_id,
                "title": identification.get("briefTitle") or identification.get("officialTitle"),
                "sponsor": sponsor_value,
                "status": status.get("overallStatus"),
                "posted": posted,
                "conditions": protocol.get("conditionsModule", {}).get("conditions") or [],
                "study_type": protocol.get("designModule", {}).get("studyType"),
            }))
            newest = max(newest or posted, posted)
        return SourceBatch(tuple(records), newest)

    def parse(self, record: SourceRecord, *, raw_hash: str, fetched_at: str) -> PublicEvent:
        item = record.payload
        title = str(item.get("title") or f"Clinical study {record.record_id}")
        status = str(item.get("status") or "status not supplied").replace("_", " ").lower()
        claim = f"ClinicalTrials.gov lists {record.record_id}, sponsored by {self.sponsor_name}, with status {status}."
        return PublicEvent(
            source_id=self.source_id,
            source_record_id=record.record_id,
            source_record_url=f"https://clinicaltrials.gov/study/{record.record_id}",
            source_first_seen_at=fetched_at,
            official_published_at=f"{item['posted']}T00:00:00Z",
            event_type="clinical_trial_first_posted",
            time_class="precondition",
            obligation_class="statutory_precondition",
            title=title,
            summary=claim,
            raw_content_hash=raw_hash,
            fetched_at=fetched_at,
            parser_version="clinicaltrials-gov-api-v2",
            entities=(EntityLink(
                observed_name=self.sponsor_name, role="company",
                entity_ref=self.entity_ref, match_method="known_alias",
                match_confidence=0.95, evidence=("LeadSponsorName",),
            ),),
            observed_claims=(ObservedClaim(
                claim, ("nct_id", "sponsor", "status", "posted"),
            ),),
            captured_fields={
                "NCT number": record.record_id,
                "lead sponsor": self.sponsor_name,
                "status": status,
                "study type": item.get("study_type"),
                "first posted": item["posted"],
            },
            topics=tuple(str(value) for value in item.get("conditions") or []),
            source_terms_version="clinicaltrials-gov-api-v2-2026",
            independence_group="clinical_trial_register",
        )
