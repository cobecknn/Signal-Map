"""Build an investigation-shaped view for a company that has no grouped signal yet.

The live investigation only exists once records from independent sources
cluster together. Any other company still deserves an outlook: what has been
collected, how activity is trending, and what to watch for.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

from .changes import event_change_key

RoutineCheck = Callable[[Mapping[str, Any]], Mapping[str, Any]]


def records_investigation(
    company: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    *,
    source_labels: Mapping[str, str],
    noise_decision: RoutineCheck | None = None,
    now: datetime | None = None,
    mode: str = "live",
) -> dict[str, Any]:
    """``company`` needs ``id``, ``name`` and optionally ``industry``."""
    now = now or datetime.now(timezone.utc)
    records = sorted(events, key=lambda event: str(event["officialPublishedAt"]))
    presented = [_present(event, source_labels, noise_decision) for event in records]
    excluded = sum(item["analysis"]["noiseFilter"].get("kept") is False for item in presented)
    name = str(company["name"])
    return {
        "mode": mode,
        "datasetLabel": "Collected public records",
        "company": {"id": str(company["id"]), "name": name, "industry": str(company.get("industry") or "Company")},
        "headline": f"No grouped signal for {name} yet",
        "events": [],
        "allEvents": presented,
        "baseline": _baseline(records, now),
        "filtering": {
            "checked": len(records),
            "filtered": excluded,
            "retained": len(records) - excluded,
            "buckets": [{"reason": "Routine records excluded from signals", "count": excluded}] if excluded else [],
        },
        "correlation": {"reasons": []},
        "interpretation": {"title": "", "notClaimed": ["That the company has announced or confirmed any project"]},
    }


def _present(
    event: Mapping[str, Any], labels: Mapping[str, str], noise_decision: RoutineCheck | None
) -> dict[str, Any]:
    noise = dict(noise_decision(event)) if noise_decision else {"kept": True, "filterReasons": []}
    return {
        **event,
        "analysis": {
            **(event.get("analysis") or {}),
            "sourceLabel": labels.get(str(event["sourceId"]), str(event["sourceId"])),
            "noiseFilter": noise,
            "retentionReasons": list(noise.get("filterReasons") or []) if noise.get("kept") is False else ["Matched to this company"],
        },
    }


def _baseline(events: Sequence[Mapping[str, Any]], now: datetime) -> dict[str, Any]:
    """Six calendar months of history plus the latest 30 days, like the live investigation."""
    current_start = now - timedelta(days=30)
    # Rows that are one public change (one listing or one response) count once.
    changes = {event_change_key(event): str(event["officialPublishedAt"]) for event in events}
    dates = [_parse(value) for value in changes.values()]
    months: list[tuple[int, int]] = []
    year, month = current_start.year, current_start.month
    for _ in range(6):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        months.append((year, month))
    months.reverse()
    history = [
        {"period": datetime(y, m, 1, tzinfo=timezone.utc).strftime("%b"), "count": sum(1 for d in dates if (d.year, d.month) == (y, m) and d < current_start)}
        for y, m in months
    ]
    current = sum(1 for d in dates if d >= current_start)
    history.append({"period": "30d", "count": current, "current": True})
    past = [point["count"] for point in history[:-1]]
    average = round(sum(past) / len(past), 2) if past else 0.0
    return {
        "history": history,
        "historicalAverage": average,
        "typicalLabel": f"About {average:.1f} changes a month",
        "currentLabel": f"{current} changes in the last 30 days",
    }


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
