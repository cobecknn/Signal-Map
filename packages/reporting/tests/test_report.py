from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from reporting import (
    DISCLAIMER,
    LlmNarrativeWriter,
    build_report,
    evidence_trend,
    to_html,
    to_markdown,
)

GENERATED = datetime(2026, 10, 1, 9, 0, tzinfo=timezone.utc)
# Two weeks after the latest record: all three dated changes fall in the last 30 days.
RECENT = datetime(2026, 8, 20, 9, 0, tzinfo=timezone.utc)


def event(event_id: str, source: str, date: str, claim: str, *, kept: bool = True) -> dict:
    return {
        "eventId": event_id,
        "sourceId": source,
        "sourceRecordId": f"rec-{event_id}",
        "sourceRecordUrl": f"https://example.gov/{event_id}",
        "sourceFirstSeenAt": "2026-08-30T01:00:00Z",
        "officialPublishedAt": date,
        "timeClass": "precondition",
        "subject": {"title": f"Title {event_id}", "summary": "summary", "topics": ["vehicle technology"]},
        "evidence": {
            "rawContentHash": f"sha256:{event_id}",
            "observedClaims": [{"text": claim, "source_fields": []}],
        },
        "analysis": {
            "sourceLabel": f"Label {source}",
            "technicalLabel": f"Tech {source}",
            "retentionReasons": ["Matched by domain"],
            "noiseFilter": {"kept": kept, "filterReasons": [], "filterVersion": "v"},
        },
    }


KEY = [
    event("e2", "us_nhtsa_vpic", "2026-08-10T00:00:00Z", "NHTSA lists a new model"),
    event("e1", "us_fcc_experimental", "2026-07-27T00:00:00Z", "The FCC lists a wireless test <grant>"),
]
ALL = [
    *KEY,
    event("e0", "global_certificate_transparency", "2026-05-01T00:00:00Z", "A routine certificate renewal", kept=False),
    event("e3", "us_nhtsa_vpic", "2026-08-12T00:00:00Z", "NHTSA lists a second trim"),
]
STRENGTH = {
    "overall": 62,
    "label": "Medium",
    "dimensions": [
        {"id": "timing", "label": "How close together", "score": 80, "detail": "14 days apart"},
        {"id": "history", "label": "Compared with past activity", "score": None, "detail": "Not enough history"},
    ],
}


def investigation(**overrides) -> dict:
    data = {
        "datasetLabel": "Current public records",
        "company": {"id": "acme", "name": "Acme Motors"},
        "headline": "Acme Motors: possible upcoming activity",
        "events": KEY,
        "allEvents": ALL,
        "signalStrength": STRENGTH,
        "baseline": {
            "history": [{"period": "Jun", "count": 0}, {"period": "Jul", "count": 1}, {"period": "30d", "count": 4, "current": True}],
            "historicalAverage": 0.5,
            "typicalLabel": "Usually 0-1 a month",
            "currentLabel": "4 recent changes",
        },
        "filtering": {"checked": 40, "filtered": 36, "retained": 4, "buckets": [{"reason": "Routine certificates", "count": 36}]},
        "correlation": {"strength": "medium", "reasons": ["Appeared within 30 days"]},
        "interpretation": {
            "title": "Possible connected-product testing",
            "summary": "The records are consistent with testing.",
            "notClaimed": ["A release date"],
            "alternatives": ["Routine updates"],
        },
        "disclaimer": "The company has not confirmed these findings.",
    }
    data.update(overrides)
    return data


def report(**overrides) -> dict:
    return build_report(investigation(**overrides), generated_at=GENERATED)


def test_report_matches_company_timeline_contract() -> None:
    result = report()

    for field in ("profileId", "topic", "generatedAt", "windowStart", "windowEnd", "clusters", "narrative", "citations", "disclaimer"):
        assert field in result
    assert result["profileId"] == "acme"
    assert result["generatedAt"] == "2026-10-01T09:00:00Z"
    assert result["windowStart"] == "2026-05-01T00:00:00Z"
    assert result["windowEnd"] == "2026-08-12T00:00:00Z"
    assert result["topic"] == "Possible connected-product testing"
    assert result["clusters"][0]["signals"] == ["e1", "e2"]
    assert result["clusters"][0]["strength"] == 0.62


def test_every_record_is_listed_in_date_order_with_timestamps_and_subject() -> None:
    evidence = report()["evidence"]

    assert [item["obsId"] for item in evidence] == ["e0", "e1", "e2", "e3"]
    assert [item["number"] for item in evidence] == [1, 2, 3, 4]
    first = evidence[0]
    assert first["publishedAt"] == "2026-05-01T00:00:00Z"
    assert first["firstSeenAt"] == "2026-08-30T01:00:00Z"
    assert first["about"] == "A routine certificate renewal"
    assert first["sourceUrl"] == "https://example.gov/e0"
    assert [item["status"] for item in evidence] == ["Excluded as routine", "Key record", "Key record", "Supporting record"]
    assert evidence[1]["timing"] == "usually comes before a launch"


def test_key_records_are_listed_even_without_all_events() -> None:
    evidence = report(allEvents=None)["evidence"]

    assert [item["obsId"] for item in evidence] == ["e1", "e2"]


def test_scoring_shows_overall_and_each_dimension() -> None:
    scoring = report()["scoring"]

    assert scoring["overall"] == 62
    assert scoring["label"] == "Medium"
    assert scoring["dimensions"][0] == {"label": "How close together", "score": 80, "detail": "14 days apart"}
    assert scoring["dimensions"][1]["score"] is None
    assert scoring["recordsChecked"] == 40
    assert scoring["setAsideReasons"] == [{"reason": "Routine certificates", "count": 36}]


def test_signal_strength_can_be_supplied_when_investigation_has_none() -> None:
    data = investigation()
    del data["signalStrength"]

    # Without any scoring the report scores the evidence itself.
    scored = build_report(data, generated_at=GENERATED)
    assert scored["scoring"]["name"] == "Evidence score"
    assert scored["outlook"]["likelihood"]["score"] == scored["scoring"]["overall"]
    supplied = build_report(data, signal_strength=STRENGTH, generated_at=GENERATED)
    assert supplied["outlook"]["likelihood"]["band"] == "Moderate"


def test_outlook_estimates_project_trend_and_stage() -> None:
    outlook = build_report(investigation(), generated_at=RECENT)["outlook"]

    assert outlook["possibleProject"] == "Possible connected-product testing"
    assert outlook["likelihood"] == {"band": "Moderate", "score": 62, "meaning": "Moderate chance that these records point to an upcoming project (62/100 signal strength)."}
    assert outlook["trend"]["direction"] == "Rising"
    assert outlook["trend"]["currentCount"] == 3  # the routine certificate is left out
    assert outlook["stage"]["preconditionRecords"] == 2
    assert outlook["stage"]["summary"].startswith("Early stage")
    assert any("FCC equipment authorisation" in item for item in outlook["watchFor"])
    assert any("NHTSA" in item for item in outlook["watchFor"])
    assert "not a prediction" in outlook["caveat"]


@pytest.mark.parametrize(
    ("score", "band"), [(30, "Low"), (45, "Moderate"), (69, "Moderate"), (70, "High")]
)
def test_likelihood_bands(score: int, band: str) -> None:
    result = report(signalStrength={**STRENGTH, "overall": score})

    assert result["outlook"]["likelihood"]["band"] == band


@pytest.mark.parametrize(
    ("current", "direction"), [(4, "Rising"), (1, "Steady"), (0, "Falling")]
)
def test_trend_direction(current: int, direction: str) -> None:
    # 18 changes over the previous 12 months is a usual 1.5 a month.
    earlier = [{"publishedAt": f"2026-{month:02d}-0{day}T00:00:00Z"} for month in range(2, 8) for day in (1, 2, 3)]
    latest = [{"publishedAt": "2026-09-20T00:00:00Z"}] * current

    trend = evidence_trend([*earlier, *latest], GENERATED)

    assert trend["historicalAverage"] == 1.5
    assert trend["direction"] == direction


def test_trend_uses_every_dated_record_not_the_collection_window() -> None:
    old = [{"publishedAt": "1992-03-01T00:00:00Z"}, {"publishedAt": "2026-05-04T00:00:00Z"}, {"publishedAt": "2026-06-04T00:00:00Z"}]
    listing = [{"publishedAt": "2026-09-30T08:00:00Z", "dated": False}]
    routine = [{"publishedAt": "2026-09-29T08:00:00Z", "status": "Excluded as routine"}]

    trend = evidence_trend([*old, *listing, *routine], GENERATED)

    assert trend["currentCount"] == 0
    assert trend["historicalAverage"] == round(2 / 12, 2)
    assert [point["count"] for point in trend["history"] if point["count"]] == [1, 1]
    assert trend["history"][-1]["period"] == "Last 30 days"
    assert "The earliest dated record is from March 1992." in trend["summary"]


def test_without_a_model_the_outlook_uses_marked_fixed_wording() -> None:
    result = build_report(investigation(), generated_at=RECENT)

    text = result["outlook"]["text"]
    assert text["source"] == "rules"
    assert text["note"] == "Written from fixed rules because no local language model is configured."
    # The fallback headline says no forecast was written instead of standing in for one.
    assert result["forecast"]["headline"] == "No forecast written for Acme Motors: no local language model is configured"
    assert "3 public changes in the last 30 days" in result["forecast"]["paragraph"]
    assert "Stage: Early stage." in result["forecast"]["paragraph"]
    quiet = report(events=[])["forecast"]["headline"]
    assert quiet == "No forecast written for Acme Motors: no local language model is configured"
    empty = report(events=[], allEvents=[])["forecast"]["headline"]
    assert empty == "No forecast written for Acme Motors: no public records have been collected yet"


def test_narrative_leads_with_the_estimate_and_cites_key_records() -> None:
    result = build_report(investigation(), generated_at=RECENT)
    first, second, third = result["narrativeParagraphs"]

    assert result["narrativeMode"] == "rules"
    assert first.startswith("SignalMap estimates a moderate chance (62/100) that Acme Motors is preparing connected-product testing [2][3].")
    assert "Activity is rising" in first
    assert "wireless test <grant> [2]." in second and "new model [3]." in second
    assert "Routine updates" not in third and "routine updates [2][3]." in third


def test_disclaimer_is_always_present() -> None:
    assert report()["disclaimer"].startswith(DISCLAIMER)
    assert "has not confirmed" in report()["disclaimer"]
    assert report(disclaimer="")["disclaimer"] == DISCLAIMER
    assert "not financial, legal or investment advice" in DISCLAIMER


def test_rule_writer_accepts_a_list_summary() -> None:
    data = investigation()
    data["interpretation"] = {**data["interpretation"], "summary": ("The records are consistent with testing.",)}

    assert "consistent with testing" in build_report(data, generated_at=GENERATED)["narrative"]


def test_company_without_grouped_signal_still_gets_an_outlook() -> None:
    result = report(events=[], signalStrength=None)

    assert result["outlook"]["hasSignal"] is False
    assert isinstance(result["outlook"]["likelihood"]["score"], int)
    assert result["scoring"]["name"] == "Evidence score"
    assert len(result["scoring"]["dimensions"]) == 6
    assert result["clusters"] == []
    assert len(result["evidence"]) == 4
    first, second = result["narrativeParagraphs"]
    assert first.startswith("No two independent public sources changed within the same 30 days")
    assert "has not found" not in result["narrative"] + result["disclaimer"]
    # The routine record [1] is left out of the records the outlook rests on.
    assert "[2][3][4]" in first
    assert "2026-08-12, Label us_nhtsa_vpic: NHTSA lists a second trim [4]." in second


def test_company_with_no_records_gets_an_empty_outlook() -> None:
    result = report(events=[], allEvents=[])

    assert result["evidence"] == []
    assert "has not collected any public records" in result["narrative"]
    assert result["disclaimer"].startswith(DISCLAIMER)
    assert "SignalMap outlook: Acme Motors" in to_html(result)
    assert "## All evidence" in to_markdown(result)


def test_llm_writer_uses_model_text_when_citations_are_valid() -> None:
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        return "Acme may be preparing a connected product [2][3].\n\nThe FCC listed a test [2]."

    result = build_report(investigation(), writer=LlmNarrativeWriter(model), generated_at=GENERATED)

    assert result["narrativeMode"] == "llm"
    assert result["narrativeParagraphs"][1] == "The FCC listed a test [2]."
    analysis = prompts[-1]  # the first prompt asks for the page-1 headline
    assert "[2] Label us_fcc_experimental, published 2026-07-27" in analysis
    assert "Estimated likelihood: Moderate" in analysis
    assert "no investment" in analysis


@pytest.mark.parametrize(
    "reply",
    [
        "A paragraph with no citation.",
        "This cites a record that does not exist [9].",
        "This cites an excluded record that was not given to the model [1].",
        "",
    ],
)
def test_llm_writer_falls_back_to_rules_on_bad_output(reply: str) -> None:
    result = build_report(investigation(), writer=LlmNarrativeWriter(lambda _: reply), generated_at=GENERATED)

    assert result["narrativeMode"].startswith("rules")
    assert result["narrative"] == report()["narrative"]


def test_llm_writer_falls_back_when_the_model_errors() -> None:
    def broken(_: str) -> str:
        raise TimeoutError("model unavailable")

    result = build_report(investigation(), writer=LlmNarrativeWriter(broken), generated_at=GENERATED)

    assert result["narrativeMode"].startswith("rules")


def test_markdown_export_lists_outlook_scoring_and_every_record() -> None:
    markdown = to_markdown(build_report(investigation(), generated_at=RECENT))

    assert markdown.startswith("# SignalMap outlook: Acme Motors")
    assert "- **Estimated likelihood:** Moderate, 62/100. Moderate chance" in markdown
    assert "- **Activity trend:** Rising." in markdown
    assert "| How close together | 80/100 | 14 days apart |" in markdown
    assert "| 1 | 2026-05-01 00:00 UTC | 2026-08-30 01:00 UTC | Label global_certificate_transparency | A routine certificate renewal | A routine certificate renewal | Excluded as routine |" in markdown
    assert "4. <https://example.gov/e3>" in markdown
    assert markdown.count(DISCLAIMER) == 2


def test_html_export_escapes_text_and_links_citations() -> None:
    html = to_html(report())

    assert "&lt;grant&gt;" in html and "<grant>" not in html
    assert '<a href="#source-2">[2]</a>' in html
    assert '<tr id="source-4">' in html
    assert 'href="https://example.gov/e3"' in html
    assert "All evidence (4 records)" in html
    assert html.count("not financial, legal or investment advice") == 2


def test_snapshot_investigation_produces_a_report() -> None:
    from packages.collectors.signalmap_collectors.automotive_demo import (
        build_demo_investigation,
    )

    result = build_report(build_demo_investigation(), generated_at=GENERATED)

    assert result["profileId"] == "general-motors"
    assert len(result["evidence"]) == 3
    assert all(item["sourceUrl"].startswith("https://") for item in result["evidence"])
    assert result["outlook"]["stage"]["summary"].startswith("Early stage")
    assert "General Motors" in result["narrative"]



def outlook_answer(**changes) -> str:
    text = {
        "headline": "Acme Motors is preparing to test a new wireless connected-car feature in its next model",
        "summary": "The FCC granted Acme Motors a wireless test licence [2], and NHTSA lists a new model [3].",
        "likelihood": "With a signal strength of 62/100, this is a moderately likely project.",
        "trend": "3 public changes appeared in the last 30 days, far above the usual 0.0 a month.",
        "stage": "Early: 2 of 2 key records are kinds that usually come before a launch.",
        "watchFor": ["An FCC equipment authorisation for the same radio", "An NHTSA recall or trim listing for the new model"],
        "caveat": "This is an estimate from public records; Acme Motors has not announced it.",
    }
    text.update(changes)
    return "Here is the outlook:\n" + json.dumps(text)


def outlook_model(answer: str):
    """A fake model: the outlook prompt gets ``answer``, the analysis prompt a valid narrative."""
    def complete(prompt: str) -> str:
        if prompt.startswith("You write the outlook section"):
            return answer
        return "Acme Motors may be testing connected features [2][3]."
    return complete


def test_the_model_writes_every_sentence_of_the_outlook() -> None:
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        return outlook_model(outlook_answer())(prompt)

    result = build_report(investigation(), writer=LlmNarrativeWriter(model), generated_at=RECENT)

    text = result["outlook"]["text"]
    assert text["source"] == "language model"
    assert text["headline"] == "Acme Motors is preparing to test a new wireless connected-car feature in its next model"
    assert result["forecast"]["headline"] == text["headline"]
    assert result["forecast"]["paragraph"].startswith("The FCC granted Acme Motors a wireless test licence [2]")
    assert "Stage: Early: 2 of 2 key records" in result["forecast"]["paragraph"]
    assert "Watch for: An FCC equipment authorisation for the same radio." in result["forecast"]["paragraph"]
    assert "not financial, legal or investment advice" not in result["forecast"]["paragraph"]
    # Computed facts go in as inputs; the wording comes back from the model.
    assert "Signal strength: 62/100" in prompts[0]
    assert "Records listed above: 2; of these, kinds that usually come before a launch: 2" in prompts[0]
    markdown = to_markdown(result)
    assert "- **Possible upcoming project:** Acme Motors is preparing to test" in markdown
    assert "- **Activity trend:** 3 public changes appeared in the last 30 days" in markdown


@pytest.mark.parametrize(("answer", "reason"), [
    (outlook_answer(headline="Acme Motors is preparing possible activity"), "the headline was vague"),
    (outlook_answer(headline="A carmaker is testing radios"), "the headline did not name the company in one sentence"),
    (outlook_answer(summary="Records show it [9]."), "the summary did not cite only the numbered records listed"),
    (outlook_answer(likelihood="This is likely."), "the likelihood did not use the computed score"),
    (outlook_answer(trend="Activity is rising fast."), "the trend did not use the computed count"),
    (outlook_answer(stage="It looks early."), "the stage did not use the computed record counts"),
    (outlook_answer(watchFor=[]), "a part of the outlook was missing"),
    ("Acme Motors is testing radios.", "did not answer in the expected format"),
])
def test_an_unusable_answer_falls_back_to_marked_fixed_wording(answer: str, reason: str) -> None:
    result = build_report(investigation(), writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT)

    text = result["outlook"]["text"]
    assert text["source"] == "rules"
    assert reason in text["note"]
    assert result["forecast"]["headline"].startswith("No forecast written for Acme Motors: ")
    assert result["forecast"]["note"] == text["note"]


def test_company_names_with_common_words_are_not_called_vague() -> None:
    data = investigation(company={"id": "ops", "name": "General Operations Group"})
    answer = outlook_answer(headline="General Operations Group is preparing to launch a drone delivery service")

    result = build_report(data, writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT)

    assert result["forecast"]["headline"] == "General Operations Group is preparing to launch a drone delivery service"


def test_without_a_grouped_signal_the_model_forecasts_from_trends_by_source() -> None:
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        return "{}"

    build_report(investigation(events=[]), writer=LlmNarrativeWriter(model), generated_at=RECENT)

    assert "Base the forecast on the trends by source" in prompts[0]
    assert "- Label us_nhtsa_vpic: 2 public changes in the last 6 months, 0 in the 6 months before, latest 2026-08-12" in prompts[0]
    assert "Public changes per year: 2021: 0" in prompts[0]


def filing(event_id: str, date: str) -> dict:
    return {**event(event_id, "us_sec_proxy", date, f"The SEC lists a 8-K filing number {event_id[-2:]} by Acme Motors"), "timeClass": "outcome"}


def quiet_investigation() -> dict:
    filings = [filing(f"f{n:02d}", f"2026-0{n}-0{n}T00:00:00Z") for n in range(1, 7)]
    return investigation(events=[], signalStrength=None, allEvents=[*filings, *ALL])


def test_a_company_without_a_grouped_signal_is_scored_from_all_its_evidence() -> None:
    result = build_report(quiet_investigation(), generated_at=RECENT)

    scoring = result["scoring"]
    assert scoring["name"] == "Evidence score"
    dimensions = {d["label"]: d["detail"] for d in scoring["dimensions"]}
    assert dimensions["Different sources"] == "3 sources changed in the last 12 months"
    assert dimensions["Kinds that usually come before a launch"] == "3 of 9 recent changes"
    assert 0 < scoring["overall"] < 100
    assert result["outlook"]["likelihood"]["score"] == scoring["overall"]
    assert f"{scoring['overall']}/100" in to_markdown(result)


def test_repeated_filings_count_once_in_the_records_the_forecast_rests_on() -> None:
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        raise OSError("offline")

    result = build_report(quiet_investigation(), writer=LlmNarrativeWriter(model), generated_at=RECENT)

    numbers = result["outlook"]["focusNumbers"]
    filings = [item["number"] for item in result["evidence"] if item["sourceId"] == "us_sec_proxy"]
    assert len(set(numbers) & set(filings)) == 1
    assert "the latest of 6 records with the same wording" in prompts[0]
    assert result["outlook"]["stage"] == {"preconditionRecords": 3, "keyRecords": 4, "summary": "Mixed. 3 of 4 records are a recent kind that usually comes before a launch."}


def test_a_stage_that_contradicts_the_records_is_asked_again() -> None:
    data = investigation(events=[], signalStrength=None, allEvents=[filing(f"f{n:02d}", f"2026-0{n}-0{n}T00:00:00Z") for n in range(1, 4)])
    first = build_report(data, generated_at=RECENT)
    numbers, score = first["outlook"]["focusNumbers"], first["outlook"]["likelihood"]["score"]
    answer = outlook_answer(
        summary=f"Acme Motors keeps filing with the SEC [{numbers[0]}].",
        likelihood=f"The evidence score is {score}/100.",
        trend=f"{first['outlook']['trend']['currentCount']} changes in the last 30 days.",
        stage="Acme Motors is at an advanced stage: 0 of 1 records usually come before a launch.",
    )
    fixed = outlook_answer(
        summary=f"Acme Motors keeps filing with the SEC [{numbers[0]}].",
        likelihood=f"The evidence score is {score}/100.",
        trend=f"{first['outlook']['trend']['currentCount']} changes in the last 30 days.",
        stage="Unclear: 0 of 1 records usually come before a launch.",
    )
    answers = iter([answer, fixed])
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        if prompt.startswith("You write the outlook section"):
            return next(answers)
        return f"Acme Motors keeps filing with the SEC [{numbers[0]}]."

    text = build_report(data, writer=LlmNarrativeWriter(model), generated_at=RECENT)["outlook"]["text"]

    assert text["source"] == "language model"
    assert text["stage"] == "Unclear: 0 of 1 records usually come before a launch."
    assert "previous answer was not used because the stage called it far along" in prompts[1]


def test_the_summary_may_cite_only_the_records_it_was_given() -> None:
    # [4] exists in the report but was not one of the key records in the prompt.
    answer = outlook_answer(summary="The FCC granted Acme Motors a wireless test licence [2], and NHTSA lists a second trim [4].")

    text = build_report(investigation(), writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT)["outlook"]["text"]

    assert text["source"] == "rules"
    assert "the summary did not cite only the numbered records listed" in text["note"]


def test_routine_repeated_filings_are_not_accepted_as_evidence_for_the_headline() -> None:
    data = quiet_investigation()
    first = build_report(data, generated_at=RECENT)
    filing_number = next(item["number"] for item in first["evidence"] if item["number"] in first["outlook"]["focusNumbers"] and item["sourceId"] == "us_sec_proxy")
    answer = outlook_answer(
        summary=f"Acme Motors filed with the SEC [{filing_number}].",
        likelihood=f"The evidence score is {first['outlook']['likelihood']['score']}/100.",
        stage="Early: 3 of 4 records usually come before a launch.",
    )

    text = build_report(data, writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT)["outlook"]["text"]

    assert text["source"] == "rules"
    assert "cited a routine filing" in text["note"]


def test_old_records_of_a_pre_launch_kind_do_not_count_as_pre_launch() -> None:
    domain = {**event("d1", "global_domain_rdap", "1988-09-01T04:00:00Z", "RDAP records domain acme.com as registered on 1988-09-01"), "timeClass": "precondition"}
    listing = {**event("v1", "us_nhtsa_vpic", "2026-08-19T08:00:00Z", "NHTSA lists 2027: Acme Roadster"), "sourceFirstSeenAt": "2026-08-19T08:00:00Z"}
    data = investigation(events=[], signalStrength=None, allEvents=[domain, listing])

    result = build_report(data, generated_at=RECENT)

    old = next(item for item in result["evidence"] if item["sourceId"] == "global_domain_rdap")
    assert old["timing"] == "is more than a year old, so it does not point to a coming launch"
    # The undated listing of a coming model year counts as recent; the 1988 registration does not.
    assert result["outlook"]["stage"]["preconditionRecords"] == 1
    assert result["outlook"]["stage"]["keyRecords"] == 2
    volume = next(d for d in result["scoring"]["dimensions"] if d["label"] == "Public changes in the last 12 months")
    assert volume["detail"] == "1 public change, including 1 listing of coming model years"


def test_counts_written_as_words_are_accepted() -> None:
    answer = outlook_answer(stage="Early: two of two key records usually come before a launch.")
    text = build_report(investigation(), writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT)["outlook"]["text"]
    assert text["source"] == "language model"


def test_while_collecting_the_report_is_written_from_the_records_so_far_and_marked_provisional() -> None:
    note = "Provisional: collection still running (4 of 10 checks)"
    answer = outlook_answer()

    result = build_report(investigation(), writer=LlmNarrativeWriter(outlook_model(answer)), generated_at=RECENT, provisional=note)

    assert result["collecting"] is False
    assert result["provisional"] == note
    assert result["outlook"]["text"]["source"] == "language model"
    assert result["outlook"]["likelihood"]["score"] == 62
    assert f"**{note}**" in to_markdown(result)


def test_while_collecting_with_no_records_yet_the_report_says_so() -> None:
    def model(prompt: str) -> str:
        raise AssertionError("nothing to ask the model about")

    result = build_report(investigation(events=[], allEvents=[], signalStrength=None), writer=LlmNarrativeWriter(model), generated_at=RECENT, provisional="Provisional: collection still running (1 of 10 checks)")

    assert result["collecting"] is True
    assert result["forecast"]["headline"] == "Collecting public records for Acme Motors"
    assert result["outlook"]["likelihood"]["score"] is None


def test_sources_checked_are_listed_in_the_report_and_documents() -> None:
    coverage = [
        {"sourceId": "us_sec_proxy", "source": "SEC filings", "status": "No SEC filer was found under this company name", "found": 0, "checkedAt": "2026-08-20T00:00:00Z"},
        {"sourceId": "us_nhtsa_vpic", "source": "NHTSA", "status": "31 records returned", "found": 31, "checkedAt": "2026-08-20T00:00:00Z"},
    ]
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        raise OSError("offline")

    result = build_report(investigation(), writer=LlmNarrativeWriter(model), generated_at=RECENT, coverage=coverage)

    assert result["outlook"]["coverage"] == coverage
    assert "- SEC filings: No SEC filer was found under this company name" in prompts[0]
    assert "NHTSA: 31" not in prompts[0]
