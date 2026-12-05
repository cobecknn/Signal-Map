"""Batch runner shared by source adapters."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from .evidence import PublicEvent
from .store import EvidenceStore, StoredEvent


@dataclass(frozen=True, slots=True)
class SourceRecord:
    record_id: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class SourceBatch:
    records: Sequence[SourceRecord]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class RunResult:
    source_id: str
    fetched: int
    new: int
    changed: int
    duplicates: int
    checkpoint: str | None


class SourceAdapter(Protocol):
    source_id: str

    def fetch(self, checkpoint: str | None) -> SourceBatch: ...

    def parse(
        self, record: SourceRecord, *, raw_hash: str, fetched_at: str
    ) -> PublicEvent: ...


def run_adapter(adapter: SourceAdapter, store: EvidenceStore) -> RunResult:
    run_id = store.start_run(adapter.source_id)
    checkpoint_key = str(getattr(adapter, "checkpoint_key", adapter.source_id))
    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    fetched = new = changed = duplicates = 0
    try:
        batch = adapter.fetch(store.get_checkpoint(checkpoint_key))
        fetched = len(batch.records)
        for record in batch.records:
            raw = json.dumps(
                record.payload, sort_keys=True, separators=(",", ":")
            ).encode()
            raw_hash = store.put_raw(
                source_id=adapter.source_id,
                source_record_id=record.record_id,
                content=raw,
                fetched_at=fetched_at,
            )
            event = adapter.parse(record, raw_hash=raw_hash, fetched_at=fetched_at)
            stored: StoredEvent = store.put_event(event)
            if stored.change_type == "new":
                new += 1
            elif stored.change_type == "duplicate":
                duplicates += 1
            else:
                changed += 1
        store.set_checkpoint(checkpoint_key, batch.next_cursor)
        store.finish_run(
            run_id,
            status="ok",
            fetched_count=fetched,
            new_count=new,
            changed_count=changed,
        )
        return RunResult(
            adapter.source_id, fetched, new, changed, duplicates, batch.next_cursor
        )
    except Exception as error:
        store.finish_run(
            run_id,
            status="failed",
            fetched_count=fetched,
            new_count=new,
            changed_count=changed,
            error=str(error),
        )
        raise
