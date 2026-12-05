from __future__ import annotations

import re
from datetime import datetime, timezone

import pytest
from reporting import (
    LlmEvidenceDescriber,
    RecordTextDescriber,
    RuleNarrativeWriter,
    build_report,
    records_investigation,
    writers_from_env,
)
from reporting.llm import (
    DEFAULT_MODEL,
    ModelUnavailableError,
    cached_and_capped,
    complete_from_env,
    fail_fast,
    http_post_json,
    openai_compatible_complete,
)

NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


def raw_event(event_id: str, source: str, date: str) -> dict:
    return {
        "eventId": event_id,
        "sourceId": source,
        "sourceRecordUrl": f"https://example.gov/{event_id}",
        "officialPublishedAt": date,
        "subject": {"title": f"Title {event_id}", "summary": f"Summary {event_id}"},
        "evidence": {"observedClaims": [{"text": f"Claim {event_id}"}]},
    }


def test_records_investigation_lists_records_and_builds_monthly_history() -> None:
    events = [
        raw_event("a", "global_certificate_transparency", "2026-09-20T00:00:00Z"),
        raw_event("b", "us_federal_register", "2026-05-03T00:00:00Z"),
        raw_event("c", "global_certificate_transparency", "2026-08-10T00:00:00Z"),
    ]
    investigation = records_investigation(
        {"id": "apple", "name": "Apple Inc."},
        events,
        source_labels={"global_certificate_transparency": "Web certificates"},
        noise_decision=lambda event: {"kept": event["eventId"] != "c", "filterReasons": ["Routine renewal"]},
        now=NOW,
    )

    assert investigation["events"] == []
    assert [event["eventId"] for event in investigation["allEvents"]] == ["b", "c", "a"]
    assert investigation["allEvents"][2]["analysis"]["sourceLabel"] == "Web certificates"
    assert investigation["allEvents"][0]["analysis"]["sourceLabel"] == "us_federal_register"
    history = investigation["baseline"]["history"]
    assert [point["period"] for point in history] == ["Mar", "Apr", "May", "Jun", "Jul", "Aug", "30d"]
    assert [point["count"] for point in history] == [0, 0, 1, 0, 0, 1, 1]
    assert investigation["filtering"] == {"checked": 3, "filtered": 1, "retained": 2, "buckets": [{"reason": "Routine records excluded from signals", "count": 1}]}

    result = build_report(investigation, generated_at=NOW)
    assert [item["status"] for item in result["evidence"]] == ["Supporting record", "Excluded as routine", "Supporting record"]
    assert result["outlook"]["trend"]["direction"] == "Steady"


class FakeServer:
    """Stands in for the local Ollama / llama.cpp server."""

    def __init__(self, text: str = "Narrative [1].", *, down: bool = False) -> None:
        self.text = text
        self.down = down
        self.calls: list[tuple[str, dict, dict, float]] = []

    def __call__(self, url: str, payload: dict, headers: dict, timeout: float) -> dict:
        self.calls.append((url, payload, headers, timeout))
        if self.down:
            raise ModelUnavailableError("connection refused")
        return {"choices": [{"message": {"role": "assistant", "content": self.text}}]}


def test_local_client_posts_chat_completion_and_returns_text() -> None:
    server = FakeServer()

    assert openai_compatible_complete(post=server)("Prompt") == "Narrative [1]."
    url, payload, headers, _ = server.calls[0]
    assert url == "http://localhost:11434/v1/chat/completions"
    assert payload["model"] == DEFAULT_MODEL == "qwen2.5:14b-instruct-q6_K"
    assert payload["messages"][1] == {"role": "user", "content": "Prompt"}
    assert "investment" in payload["messages"][0]["content"]
    assert headers == {}


def test_local_client_drops_qwen_thinking_and_sends_key_when_set() -> None:
    server = FakeServer("<think>reasoning</think>\nAnswer [1].")

    text = openai_compatible_complete(base_url="http://127.0.0.1:8080/v1/", api_key="k", post=server)("Prompt")

    assert text == "Answer [1]."
    assert server.calls[0][0] == "http://127.0.0.1:8080/v1/chat/completions"
    assert server.calls[0][2] == {"Authorization": "Bearer k"}


def test_unreachable_server_fails_fast_until_retry_time() -> None:
    server = FakeServer(down=True)
    now = [0.0]
    complete = fail_fast(openai_compatible_complete(post=server), retry_after=60, clock=lambda: now[0])

    for _ in range(3):
        with pytest.raises(ModelUnavailableError):
            complete("Prompt")
    assert len(server.calls) == 1

    server.down = False
    now[0] = 61
    assert complete("Prompt") == "Narrative [1]."


def test_real_http_client_reports_a_closed_port_as_unavailable() -> None:
    with pytest.raises(ModelUnavailableError):
        http_post_json("http://127.0.0.1:9/v1/chat/completions", {}, {}, 2)


def test_cache_reuses_answers_and_cap_stops_calls() -> None:
    calls: list[str] = []

    def model(prompt: str) -> str:
        calls.append(prompt)
        return prompt.upper()

    capped = cached_and_capped(model, max_calls=2)
    assert capped("a") == "A"
    assert capped("a") == "A"
    assert capped("b") == "B"
    with pytest.raises(RuntimeError):
        capped("c")
    assert calls == ["a", "b"]


def test_switched_off_means_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    assert complete_from_env({"SIGNALMAP_LLM": "off"}) is None
    monkeypatch.setenv("SIGNALMAP_LLM", "off")

    narrative_writer, describer = writers_from_env()

    assert isinstance(narrative_writer, RuleNarrativeWriter)
    assert isinstance(describer, RecordTextDescriber)


def test_environment_configures_the_local_server() -> None:
    server = FakeServer()
    complete = complete_from_env(
        {"SIGNALMAP_LLM_BASE_URL": "http://localhost:1234/v1", "SIGNALMAP_LLM_MODEL": "qwen3:8b"}, post=server
    )

    assert complete is not None
    assert complete("Prompt") == "Narrative [1]."
    assert server.calls[0][0] == "http://localhost:1234/v1/chat/completions"
    assert server.calls[0][1]["model"] == "qwen3:8b"


def evidence_item(number: int, *, key: bool = False, date: str = "2026-09-01") -> dict:
    return {
        "number": number,
        "keyRecord": key,
        "publishedAt": f"{date}T00:00:00Z",
        "sourceLabel": "FCC equipment authorization",
        "title": f"Grant {number}",
        "about": f"Record {number} text",
        "technicalLabel": "FCC grant",
        "topics": ["radio"],
        "timing": "Before launch",
    }


def test_descriptions_are_parsed_per_record_and_bad_lines_dropped() -> None:
    prompts: list[str] = []

    def model(prompt: str) -> str:
        prompts.append(prompt)
        return (
            "[1] An FCC grant for a radio module.\n"
            "[2] See https://example.com for details.\n"
            "[9] A record that was not asked for.\n"
            "Some chatter."
        )

    describer = LlmEvidenceDescriber(model)
    descriptions = describer.describe("Example Motors", [evidence_item(1), evidence_item(2)])

    assert descriptions == {1: "An FCC grant for a radio module."}
    assert describer.mode == "language model"
    assert "Example Motors" in prompts[0]
    assert "record text: Record 1 text" in prompts[0]
    assert "Use only that record's own fields" in prompts[0]


def test_describer_batches_key_records_first_and_respects_limit() -> None:
    batches: list[list[int]] = []

    def model(prompt: str) -> str:
        numbers = [int(n) for n in re.findall(r"^\[(\d+)\]$", prompt, re.MULTILINE)]
        batches.append(numbers)
        return "\n".join(f"[{n}] Described {n}." for n in numbers)

    items = [evidence_item(n, key=n == 2, date=f"2026-09-{n:02d}") for n in range(1, 6)]
    descriptions = LlmEvidenceDescriber(model, batch_size=2, limit=3).describe("X", items)

    assert batches == [[2, 5], [4]]
    assert sorted(descriptions) == [2, 4, 5]


def test_describer_reports_when_the_model_is_unavailable() -> None:
    def model(prompt: str) -> str:
        raise ModelUnavailableError("down")

    describer = LlmEvidenceDescriber(model)

    assert describer.describe("X", [evidence_item(1)]) == {}
    assert describer.mode == "record text (language model unavailable)"


def test_report_uses_model_descriptions_and_keeps_record_text() -> None:
    def model(prompt: str) -> str:
        if "one plain-English sentence" in prompt:
            return "[1] A plain description of the first record."
        raise ModelUnavailableError("narrative falls back")

    narrative_writer, describer = writers_from_env(model)
    investigation = records_investigation(
        {"id": "example", "name": "Example Motors", "industry": "Automotive"},
        [raw_event("e1", "fcc", "2026-08-01"), raw_event("e2", "nhtsa", "2026-09-01")],
        source_labels={"fcc": "FCC", "nhtsa": "NHTSA"},
        now=NOW,
    )
    result = build_report(investigation, writer=narrative_writer, describer=describer, generated_at=NOW)

    first, second = result["evidence"]
    assert first["description"] == "A plain description of the first record."
    assert first["descriptionSource"] == "language model"
    assert first["about"] != first["description"]
    assert second["description"] == second["about"]
    assert second["descriptionSource"] == "record text"
    assert result["descriptionMode"] == "language model"
    assert result["narrativeMode"] == "rules (language model fallback)"


def test_report_without_a_model_describes_records_by_their_text() -> None:
    narrative_writer, describer = RuleNarrativeWriter(), RecordTextDescriber()
    investigation = records_investigation(
        {"id": "example", "name": "Example Motors", "industry": "Automotive"},
        [raw_event("e1", "fcc", "2026-08-01")],
        source_labels={"fcc": "FCC"},
        now=NOW,
    )
    result = build_report(investigation, writer=narrative_writer, describer=describer, generated_at=NOW)

    assert result["evidence"][0]["description"] == result["evidence"][0]["about"]
    assert result["descriptionMode"] == "record text"


def vpic_event(model: str, make: str = "CHEVROLET") -> dict:
    event = raw_event(f"vpic-{make}-{model}", "us_nhtsa_vpic", "2026-10-01T14:15:00Z")
    event["sourceRecordUrl"] = f"https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMakeYear/make/{make}/modelyear/2027?format=json"
    event["subject"]["title"] = f"2027 {make.title()} {model} listed"
    return event


def test_rows_from_one_source_response_become_one_evidence_item() -> None:
    events = [
        raw_event("fcc", "us_fcc_experimental", "2026-09-01T16:59:00Z"),
        vpic_event("Tahoe"), vpic_event("Silverado"), vpic_event("Trax"),
        vpic_event("Canyon", "GMC"), vpic_event("Sierra", "GMC"),
    ]
    investigation = records_investigation(
        {"id": "general-motors", "name": "General Motors"}, events,
        source_labels={"us_nhtsa_vpic": "NHTSA vehicle information"}, now=NOW,
    )

    result = build_report(investigation, generated_at=NOW)

    evidence = result["evidence"]
    assert [item["number"] for item in evidence] == [1, 2, 3]
    assert result["recordCount"] == 6
    chevrolet = next(item for item in evidence if "Chevrolet" in item["about"])
    assert chevrolet["about"] == "NHTSA vehicle information lists 3 records, published together: 2027 Chevrolet: Silverado, Tahoe, Trax."
    assert [member["obsId"] for member in chevrolet["records"]] == ["vpic-CHEVROLET-Silverado", "vpic-CHEVROLET-Tahoe", "vpic-CHEVROLET-Trax"]
    assert len(result["citations"]) == 3
    assert result["outlook"]["trend"]["currentCount"] == 3  # changes, not rows
    assert evidence[0]["records"] == [{key: evidence[0][key] for key in ("obsId", "title", "about", "status", "keyRecord", "sourceRecordId", "sourceUrl", "rawContentHash")}]


def test_a_grouped_key_record_keeps_its_citation() -> None:
    events = [raw_event("fcc", "us_fcc_experimental", "2026-09-01T16:59:00Z"), vpic_event("Canyon", "GMC"), vpic_event("Sierra", "GMC")]
    investigation = records_investigation({"id": "general-motors", "name": "General Motors"}, events, source_labels={}, now=NOW)
    investigation["events"] = [investigation["allEvents"][0], investigation["allEvents"][1]]

    result = build_report(investigation, generated_at=NOW)

    group = result["evidence"][1]
    assert group["keyRecord"] is True
    assert group["status"] == "Key record"
    assert [member["keyRecord"] for member in group["records"]] == [True, False]
    assert result["clusters"][0]["citationNumbers"] == [1, 2]


def test_undated_catalogue_rows_from_every_lookup_are_one_item() -> None:
    events = [raw_event("fcc", "us_fcc_experimental", "2026-09-01T16:59:00Z")]
    for model, make in (("Tahoe", "CHEVROLET"), ("Trax", "CHEVROLET"), ("Canyon", "GMC"), ("Lyriq", "CADILLAC")):
        event = vpic_event(model, make)
        event["sourceFirstSeenAt"] = event["officialPublishedAt"]  # vPIC gives no publication date
        events.append(event)
    investigation = records_investigation(
        {"id": "general-motors", "name": "General Motors"}, events,
        source_labels={"us_nhtsa_vpic": "NHTSA vehicle information"}, now=NOW,
    )

    result = build_report(investigation, generated_at=NOW)

    assert len(result["evidence"]) == 2
    catalogue = result["evidence"][1]
    assert catalogue["dated"] is False
    assert catalogue["about"].startswith("NHTSA vehicle information lists 4 records in one listing collected on 2026-10-01: 2027:")
    assert result["evidence"][0]["dated"] is True
    assert result["outlook"]["trend"]["currentCount"] == 1  # a listing with no publication date says nothing about timing


def test_any_source_produces_a_report_even_without_a_label_or_hint() -> None:
    events = [
        raw_event("tender", "au_austender_opportunities", "2026-09-10T00:00:00Z"),
        raw_event("brand-new", "xx_new_public_register", "2026-09-12T00:00:00Z"),
    ]
    investigation = records_investigation(
        {"id": "example", "name": "Example Pty Ltd"}, events,
        source_labels={"au_austender_opportunities": "AusTender opportunities"}, now=NOW,
    )

    result = build_report(investigation, generated_at=NOW)

    assert [item["sourceLabel"] for item in result["evidence"]] == ["AusTender opportunities", "xx_new_public_register"]
    assert result["outlook"]["watchFor"]  # falls back to a generic hint for unknown sources
    assert all(item["dated"] for item in result["evidence"])
