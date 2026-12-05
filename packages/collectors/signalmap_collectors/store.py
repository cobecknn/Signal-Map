"""SQLite evidence store with raw caching, history, checkpoints and run health."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Self

from .evidence import PublicEvent, content_hash


@dataclass(frozen=True, slots=True)
class StoredEvent:
    event_id: str
    version: int
    change_type: str
    raw_hash: str


class EvidenceStore:
    def __init__(
        self,
        path: str | Path,
        *,
        max_record_bytes: int = 5_000_000,
        max_total_bytes: int = 1_000_000_000,
    ) -> None:
        self.path = str(path)
        self.max_record_bytes = max_record_bytes
        self.max_total_bytes = max_total_bytes
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _create_tables(self) -> None:
        self.connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS raw_records (
                raw_hash TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                source_record_id TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                media_type TEXT NOT NULL,
                content BLOB NOT NULL,
                byte_count INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS raw_source_record
                ON raw_records(source_id, source_record_id);
            CREATE TABLE IF NOT EXISTS event_versions (
                event_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                source_id TEXT NOT NULL,
                source_record_id TEXT NOT NULL,
                raw_hash TEXT NOT NULL REFERENCES raw_records(raw_hash),
                change_type TEXT NOT NULL,
                event_json TEXT NOT NULL,
                seen_at TEXT NOT NULL,
                is_current INTEGER NOT NULL,
                PRIMARY KEY(event_id, version),
                UNIQUE(event_id, raw_hash)
            );
            CREATE INDEX IF NOT EXISTS current_events
                ON event_versions(event_id, is_current);
            CREATE TABLE IF NOT EXISTS checkpoints (
                source_id TEXT PRIMARY KEY,
                cursor TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL,
                fetched_count INTEGER NOT NULL DEFAULT 0,
                new_count INTEGER NOT NULL DEFAULT 0,
                changed_count INTEGER NOT NULL DEFAULT 0,
                error TEXT
            );
            CREATE TABLE IF NOT EXISTS collector_state (
                state_key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        self.connection.commit()

    def put_raw(
        self,
        *,
        source_id: str,
        source_record_id: str,
        content: bytes,
        fetched_at: str,
        media_type: str = "application/json",
    ) -> str:
        if len(content) > self.max_record_bytes:
            raise ValueError("raw record is larger than the per-record limit")
        raw_hash = content_hash(content)
        exists = self.connection.execute(
            "SELECT 1 FROM raw_records WHERE raw_hash = ?", (raw_hash,)
        ).fetchone()
        if exists:
            return raw_hash
        current_size = self.connection.execute(
            "SELECT COALESCE(SUM(byte_count), 0) AS size FROM raw_records"
        ).fetchone()["size"]
        if current_size + len(content) > self.max_total_bytes:
            raise ValueError("raw cache has reached its size limit")
        self.connection.execute(
            """INSERT INTO raw_records
               (raw_hash, source_id, source_record_id, fetched_at, media_type, content, byte_count)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                raw_hash,
                source_id,
                source_record_id,
                fetched_at,
                media_type,
                content,
                len(content),
            ),
        )
        self.connection.commit()
        return raw_hash

    def put_event(
        self, event: PublicEvent, *, change_type: str | None = None
    ) -> StoredEvent:
        event_json = json.dumps(event.to_dict(), sort_keys=True, separators=(",", ":"))
        previous = self.connection.execute(
            """SELECT version, raw_hash, event_json FROM event_versions
               WHERE event_id = ? AND is_current = 1""",
            (event.event_id,),
        ).fetchone()
        if previous and previous["raw_hash"] == event.raw_content_hash:
            return StoredEvent(
                event.event_id, previous["version"], "duplicate", previous["raw_hash"]
            )

        version = 1 if previous is None else previous["version"] + 1
        detected = change_type or (
            "new"
            if previous is None
            else _change_type(previous["event_json"], event_json)
        )
        with self.connection:
            self.connection.execute(
                "UPDATE event_versions SET is_current = 0 WHERE event_id = ?",
                (event.event_id,),
            )
            self.connection.execute(
                """INSERT INTO event_versions
                   (event_id, version, source_id, source_record_id, raw_hash, change_type,
                    event_json, seen_at, is_current)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (
                    event.event_id,
                    version,
                    event.source_id,
                    event.source_record_id,
                    event.raw_content_hash,
                    detected,
                    event_json,
                    event.fetched_at,
                ),
            )
        return StoredEvent(event.event_id, version, detected, event.raw_content_hash)

    def get_raw(self, raw_hash: str) -> bytes | None:
        row = self.connection.execute(
            "SELECT content FROM raw_records WHERE raw_hash = ?", (raw_hash,)
        ).fetchone()
        return None if row is None else bytes(row["content"])

    def current_events(self, *, source_id: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT event_json FROM event_versions WHERE is_current = 1"
        parameters: tuple[str, ...] = ()
        if source_id:
            query += " AND source_id = ?"
            parameters = (source_id,)
        rows = self.connection.execute(
            query + " ORDER BY seen_at", parameters
        ).fetchall()
        return [json.loads(row["event_json"]) for row in rows]

    def prune_before(self, cutoff: str) -> int:
        """Remove current observations older than cutoff and orphaned raw blobs."""
        with self.connection:
            rows = self.connection.execute(
                "SELECT event_id FROM event_versions WHERE is_current = 1 AND json_extract(event_json, '$.officialPublishedAt') < ?",
                (cutoff,),
            ).fetchall()
            for row in rows:
                self.connection.execute("DELETE FROM event_versions WHERE event_id = ?", (row["event_id"],))
            self.connection.execute("DELETE FROM raw_records WHERE raw_hash NOT IN (SELECT raw_hash FROM event_versions)")
        return len(rows)

    def summary(self) -> dict[str, Any]:
        event_count = self.connection.execute(
            "SELECT COUNT(*) AS count FROM event_versions WHERE is_current = 1"
        ).fetchone()["count"]
        raw_count = self.connection.execute(
            "SELECT COUNT(*) AS count FROM raw_records"
        ).fetchone()["count"]
        raw_bytes = self.connection.execute(
            "SELECT COALESCE(SUM(byte_count), 0) AS size FROM raw_records"
        ).fetchone()["size"]
        failed_runs = self.connection.execute(
            "SELECT COUNT(*) AS count FROM source_runs WHERE status = 'failed'"
        ).fetchone()["count"]
        return {
            "currentEvents": int(event_count),
            "rawRecords": int(raw_count),
            "rawBytes": int(raw_bytes),
            "failedRuns": int(failed_runs),
        }

    def source_health(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """SELECT runs.source_id, runs.finished_at, runs.status, runs.fetched_count,
                      runs.new_count, runs.changed_count, runs.error, checkpoints.cursor,
                      checkpoints.updated_at AS checkpoint_updated_at
               FROM source_runs AS runs
               LEFT JOIN checkpoints ON checkpoints.source_id = runs.source_id
               WHERE runs.id IN (SELECT MAX(id) FROM source_runs GROUP BY source_id)
               ORDER BY runs.source_id"""
        ).fetchall()
        return [dict(row) for row in rows]

    def get_checkpoint(self, source_id: str) -> str | None:
        row = self.connection.execute(
            "SELECT cursor FROM checkpoints WHERE source_id = ?", (source_id,)
        ).fetchone()
        return None if row is None else row["cursor"]

    def set_checkpoint(self, source_id: str, cursor: str | None) -> None:
        now = _now()
        with self.connection:
            self.connection.execute(
                """INSERT INTO checkpoints(source_id, cursor, updated_at) VALUES (?, ?, ?)
                   ON CONFLICT(source_id) DO UPDATE SET cursor = excluded.cursor,
                   updated_at = excluded.updated_at""",
                (source_id, cursor, now),
            )

    def get_collector_state(self, state_key: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT value_json FROM collector_state WHERE state_key = ?", (state_key,)
        ).fetchone()
        return None if row is None else json.loads(row["value_json"])

    def set_collector_state(self, state_key: str, value: dict[str, Any]) -> None:
        value_json = json.dumps(value, sort_keys=True, separators=(",", ":"))
        with self.connection:
            self.connection.execute(
                """INSERT INTO collector_state(state_key, value_json, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(state_key) DO UPDATE SET value_json = excluded.value_json,
                   updated_at = excluded.updated_at""",
                (state_key, value_json, _now()),
            )

    def start_run(self, source_id: str) -> int:
        cursor = self.connection.execute(
            "INSERT INTO source_runs(source_id, started_at, status) VALUES (?, ?, 'running')",
            (source_id, _now()),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        fetched_count: int,
        new_count: int,
        changed_count: int,
        error: str | None = None,
    ) -> None:
        with self.connection:
            self.connection.execute(
                """UPDATE source_runs SET finished_at = ?, status = ?, fetched_count = ?,
                   new_count = ?, changed_count = ?, error = ? WHERE id = ?""",
                (
                    _now(),
                    status,
                    fetched_count,
                    new_count,
                    changed_count,
                    error,
                    run_id,
                ),
            )


def _change_type(previous_json: str, current_json: str) -> str:
    previous = json.loads(previous_json)
    current = json.loads(current_json)
    previous_status = (
        previous.get("evidence", {}).get("capturedFields", {}).get("status")
    )
    current_status = current.get("evidence", {}).get("capturedFields", {}).get("status")
    if previous_status != current_status and current_status:
        if str(current_status).lower() in {"withdrawn", "cancelled", "canceled"}:
            return "withdrawn"
        return "status_transition"
    return "amended"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
