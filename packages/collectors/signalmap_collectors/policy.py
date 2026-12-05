"""Collection limits used to keep the free data cache controlled."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CollectionPolicy:
    allow_paid_sources: bool
    max_record_bytes: int
    max_total_bytes: int
    keep_old_versions: bool
    default_retention_days: int
    default_batch_size: int
    minimum_seconds_between_requests: float
    maximum_retries: int
    blocked_fields: tuple[str, ...]
    companies_only: bool

    @classmethod
    def load(cls, path: str | Path) -> CollectionPolicy:
        data = json.loads(Path(path).read_text())
        cache = data["cache"]
        collection = data["collection"]
        privacy = data["privacy"]
        policy = cls(
            allow_paid_sources=bool(data["allowPaidSources"]),
            max_record_bytes=int(cache["maxRecordBytes"]),
            max_total_bytes=int(cache["maxTotalBytes"]),
            keep_old_versions=bool(cache["keepOldVersions"]),
            default_retention_days=int(cache["defaultRetentionDays"]),
            default_batch_size=int(collection["defaultBatchSize"]),
            minimum_seconds_between_requests=float(
                collection["minimumSecondsBetweenRequests"]
            ),
            maximum_retries=int(collection["maximumRetries"]),
            blocked_fields=tuple(str(field) for field in privacy["blockedFields"]),
            companies_only=bool(privacy["companiesOnly"]),
        )
        policy.validate()
        return policy

    def validate(self) -> None:
        if self.allow_paid_sources:
            raise ValueError("the prototype must not use paid data sources")
        if self.max_record_bytes <= 0 or self.max_total_bytes < self.max_record_bytes:
            raise ValueError("cache size limits are invalid")
        if self.default_batch_size < 1 or self.default_batch_size > 1000:
            raise ValueError("batch size must be between 1 and 1000")
        if self.minimum_seconds_between_requests < 0:
            raise ValueError("request delay cannot be negative")
        if self.maximum_retries < 0 or self.maximum_retries > 10:
            raise ValueError("retry count is outside the safe range")
        if not self.companies_only:
            raise ValueError("SignalMap collection must remain company focused")

    def remove_blocked_fields(self, record: dict) -> dict:
        blocked = set(self.blocked_fields)
        return {key: value for key, value in record.items() if key not in blocked}
