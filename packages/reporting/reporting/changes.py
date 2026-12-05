"""When several collected rows are really one public change.

A source such as the NHTSA vPIC catalogue has no publication date: SignalMap
records the time it fetched the list, and every model in every make lookup
gets that same time. Those rows are one catalogue snapshot, not separate
events, so they count as one change per source per collection day. Dated
records are grouped only when one source response published them together.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def is_undated(published_at: str, first_seen_at: str) -> bool:
    """True when the only date is the collection time, not a publication date."""
    return bool(first_seen_at) and published_at == first_seen_at


def change_key(source_id: str, url: str, published_at: str, first_seen_at: str) -> tuple[str, str, str]:
    if is_undated(published_at, first_seen_at):
        return (source_id, "collected", published_at[:10])
    return (source_id, url, published_at[:10])


def event_change_key(event: Mapping[str, Any]) -> tuple[str, str, str]:
    return change_key(
        str(event["sourceId"]),
        str(event.get("sourceRecordUrl") or event["eventId"]),
        str(event["officialPublishedAt"]),
        str(event.get("sourceFirstSeenAt") or ""),
    )
