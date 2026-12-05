from packages.collectors.signalmap_collectors.adapters import ClinicalTrialsGovAdapter


class FakeClinicalTrialsHttp:
    def get_json(self, url: str):
        assert "query.spons=Pfizer" in url
        return {
            "studies": [{
                "protocolSection": {
                    "identificationModule": {
                        "nctId": "NCT07792941",
                        "briefTitle": "Study of a medicine in healthy adults",
                    },
                    "sponsorCollaboratorsModule": {
                        "leadSponsor": {"name": "Pfizer"},
                    },
                    "statusModule": {
                        "overallStatus": "NOT_YET_RECRUITING",
                        "studyFirstPostDateStruct": {"date": "2026-08-28"},
                    },
                    "conditionsModule": {"conditions": ["Healthy Volunteers"]},
                    "designModule": {"studyType": "INTERVENTIONAL"},
                },
            }],
        }


def test_clinical_trials_adapter_keeps_exact_lead_sponsor_records() -> None:
    adapter = ClinicalTrialsGovAdapter(
        "Pfizer", entity_ref="us-manufacturer:pfizer", http=FakeClinicalTrialsHttp()
    )

    batch = adapter.fetch(None)
    event = adapter.parse(
        batch.records[0], raw_hash="sha256:" + "a" * 64, fetched_at="2026-08-30T00:00:00Z"
    )

    assert batch.next_cursor == "2026-08-28"
    assert event.source_id == "sector_clinical_trials"
    assert event.entities[0].entity_ref == "us-manufacturer:pfizer"
    assert event.captured_fields["status"] == "not yet recruiting"
