from __future__ import annotations

from scripts.run_public_evidence_demo import run


def test_demo_keeps_strong_records_and_supporting_clues_together(tmp_path) -> None:
    timeline = run(tmp_path / "demo.sqlite")

    assert timeline["companyName"] == "Example Systems Pty Ltd"
    assert len(timeline["events"]) == 7
    assert len(timeline["clusters"]) == 1
    assert timeline["clusters"][0]["strength"] == "strong"
    assert "global_voluntary_company_activity" in {
        event["sourceId"] for event in timeline["events"]
    }
    assert "global_domain_rdap" in {event["sourceId"] for event in timeline["events"]}
    assert "does not confirm" in timeline["disclaimer"]
