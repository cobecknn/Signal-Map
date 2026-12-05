from __future__ import annotations

from dataclasses import replace

import pytest

from packages.collectors.signalmap_collectors.evidence import (
    EntityLink,
    ObservedClaim,
    PublicEvent,
    content_hash,
)
from packages.collectors.signalmap_collectors.pipeline import (
    SourceBatch,
    SourceRecord,
    run_adapter,
)
from packages.collectors.signalmap_collectors.store import EvidenceStore


def make_event(*, raw_hash: str, status: str = "open") -> PublicEvent:
    return PublicEvent(
        source_id="test_public_notices",
        source_record_id="notice-1",
        source_record_url="https://example.gov/notices/notice-1",
        source_first_seen_at="2026-08-19T00:00:00Z",
        official_published_at="2026-08-18T00:00:00Z",
        event_type="application_published",
        time_class="predecision",
        obligation_class="regulatory_predecision_publication",
        title="Example application",
        summary="Example Pty Ltd filed an application.",
        raw_content_hash=raw_hash,
        fetched_at="2026-08-19T00:00:00Z",
        parser_version="test",
        entities=(
            EntityLink(
                observed_name="Example Pty Ltd",
                role="applicant",
                entity_ref="unresolved:example-pty-ltd",
            ),
        ),
        observed_claims=(
            ObservedClaim(
                "Example Pty Ltd filed an application.", ("applicant", "status")
            ),
        ),
        captured_fields={"status": status},
        independence_group="test_authority",
    )


def test_store_deduplicates_raw_records_and_keeps_event_history(tmp_path) -> None:
    first_content = b'{"status":"open"}'
    second_content = b'{"status":"withdrawn"}'
    with EvidenceStore(tmp_path / "evidence.sqlite") as store:
        first_hash = store.put_raw(
            source_id="test_public_notices",
            source_record_id="notice-1",
            content=first_content,
            fetched_at="2026-08-19T00:00:00Z",
        )
        assert (
            store.put_raw(
                source_id="test_public_notices",
                source_record_id="notice-1",
                content=first_content,
                fetched_at="2026-08-19T00:01:00Z",
            )
            == first_hash
        )
        first = store.put_event(make_event(raw_hash=first_hash))
        repeated = store.put_event(make_event(raw_hash=first_hash))

        second_hash = store.put_raw(
            source_id="test_public_notices",
            source_record_id="notice-1",
            content=second_content,
            fetched_at="2026-08-20T00:00:00Z",
        )
        changed = store.put_event(make_event(raw_hash=second_hash, status="withdrawn"))

        assert first.change_type == "new"
        assert repeated.change_type == "duplicate"
        assert changed.change_type == "withdrawn"
        assert changed.version == 2
        assert store.get_raw(first_hash) == first_content
        assert (
            store.current_events()[0]["evidence"]["capturedFields"]["status"]
            == "withdrawn"
        )


def test_store_enforces_raw_cache_limits(tmp_path) -> None:
    with (
        EvidenceStore(tmp_path / "small.sqlite", max_record_bytes=5) as store,
        pytest.raises(ValueError, match="per-record"),
    ):
        store.put_raw(
            source_id="test",
            source_record_id="large",
            content=b"123456",
            fetched_at="2026-08-19T00:00:00Z",
        )


class FakeAdapter:
    source_id = "test_public_notices"

    def __init__(self, status: str = "open") -> None:
        self.status = status

    def fetch(self, checkpoint: str | None) -> SourceBatch:
        return SourceBatch(
            records=(SourceRecord("notice-1", {"status": self.status}),),
            next_cursor="page-2",
        )

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent:
        return replace(
            make_event(raw_hash=raw_hash, status=str(record.payload["status"])),
            fetched_at=fetched_at,
        )


def test_batch_runner_saves_records_and_checkpoint(tmp_path) -> None:
    with EvidenceStore(tmp_path / "pipeline.sqlite") as store:
        first = run_adapter(FakeAdapter(), store)
        second = run_adapter(FakeAdapter(), store)

        assert first.new == 1
        assert second.duplicates == 1
        assert store.get_checkpoint("test_public_notices") == "page-2"


def test_batch_runner_keeps_per_target_checkpoints_separate(tmp_path) -> None:
    first_adapter = FakeAdapter()
    first_adapter.checkpoint_key = "test_public_notices:company-a"
    second_adapter = FakeAdapter()
    second_adapter.checkpoint_key = "test_public_notices:company-b"

    with EvidenceStore(tmp_path / "target-checkpoints.sqlite") as store:
        run_adapter(first_adapter, store)
        run_adapter(second_adapter, store)

        assert store.get_checkpoint("test_public_notices:company-a") == "page-2"
        assert store.get_checkpoint("test_public_notices:company-b") == "page-2"


def test_entity_links_do_not_accept_guessing_as_a_stable_match() -> None:
    with pytest.raises(ValueError, match="stable ID"):
        EntityLink(
            observed_name="Example",
            role="company",
            entity_ref="company:example",
            match_method="stable_identifier",
            match_confidence=1,
        )


def test_content_hash_is_stable() -> None:
    assert content_hash(b"same") == content_hash(b"same")
    assert content_hash(b"same") != content_hash(b"different")


def test_store_round_trips_collector_state(tmp_path) -> None:
    with EvidenceStore(tmp_path / "state.sqlite") as store:
        assert store.get_collector_state("github:profile:org") is None
        store.set_collector_state(
            "github:profile:org", {"repositories": {"1": {"topics": ["new"]}}}
        )

        assert store.get_collector_state("github:profile:org") == {
            "repositories": {"1": {"topics": ["new"]}}
        }
