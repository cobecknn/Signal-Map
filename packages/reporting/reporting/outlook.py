"""Estimate the activity trend and the possible upcoming project behind a set of records.

These are estimates from public records, not predictions or announcements.
Every number here comes from the investigation's own scoring and history.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

# What a later public record would look like if the possible project goes ahead.
WATCH_FOR = {
    "us_fcc_experimental": "An FCC equipment authorisation (FCC ID) or a renewed experimental licence for the same technology",
    "us_nhtsa_vpic": "More NHTSA model, recall or manufacturer records for the same model or model year",
    "global_certificate_transparency": "More certificates on the same domains, or the new hostnames going live",
    "global_domain_rdap": "Changes to the registration or name servers of the same domains",
    "us_federal_register": "A follow-up agency notice, comment period or decision on the same matter",
    "us_sec_proxy": "A later SEC filing that names the same programme",
    "us_sec_registration": "An amended or effective registration statement",
    "sector_clinical_trials": "A status change, new site or results posting on the same study",
    "au_nsw_online_da": "A determination, modification or construction certificate for the same development",
    "au_austender_opportunities": "A contract award notice for the same tender",
    "au_accc_acquisitions": "An ACCC decision or public review timetable for the same acquisition",
    "uk_companies_house": "New filings, officers or charges for the same company",
}

TIME_CLASS_LABELS = {
    "precondition": "usually comes before a launch",
    "announcement": "is itself a public announcement",
    "outcome": "records something that has already happened",
}


def build_outlook(
    investigation: Mapping[str, Any],
    key_records: Sequence[Mapping[str, Any]],
    strength: Mapping[str, Any] | None,
) -> dict[str, Any]:
    interpretation = investigation.get("interpretation") or {}
    company = str(investigation["company"]["name"])
    if not key_records:
        # No grouped signal: the report replaces likelihood, stage and watch-for
        # with values computed from all the company's evidence (see evidence_score).
        return {
            "hasSignal": False,
            "possibleProject": "",
            "likelihood": likelihood(strength),
            "trend": _trend(investigation.get("baseline") or {}),
            "stage": stage([]),
            "watchFor": watch_for(list(investigation.get("allEvents") or [])),
            "alternatives": [],
            "notClaimed": list(interpretation.get("notClaimed") or []),
            "caveat": (
                f"This is SignalMap's estimate from public records. {company} has not announced it, and no two "
                "independent sources changed within the same 30 days, so it rests on the longer trends."
            ),
        }
    return {
        "hasSignal": True,
        "possibleProject": str(interpretation.get("title") or investigation.get("headline") or ""),
        "likelihood": likelihood(strength),
        "trend": _trend(investigation.get("baseline") or {}),
        "stage": stage(key_records),
        "watchFor": watch_for(key_records),
        "alternatives": list(interpretation.get("alternatives") or []),
        "notClaimed": list(interpretation.get("notClaimed") or []),
        "caveat": (
            f"This is SignalMap's estimate from public records. {company} has not announced it, "
            "and it is not a prediction that the project exists or will launch."
        ),
    }


def likelihood(strength: Mapping[str, Any] | None) -> dict[str, Any]:
    score = (strength or {}).get("overall")
    if not isinstance(score, (int, float)):
        return {"band": "Not scored", "score": None, "meaning": "There is not enough scoring to estimate how likely these records are to share one project."}
    band = "Low" if score < 45 else "Moderate" if score < 70 else "High"
    name = str((strength or {}).get("name") or "signal strength").lower()
    return {
        "band": band,
        "score": score,
        "meaning": f"{band} chance that these records point to an upcoming project ({score}/100 {name}).",
    }


def _trend(baseline: Mapping[str, Any]) -> dict[str, Any]:
    history = list(baseline.get("history") or [])
    current = next((point for point in reversed(history) if point.get("current")), history[-1] if history else None)
    if current is None:
        return {"direction": "Unknown", "summary": "No activity history has been saved yet.", "history": []}
    past = [point["count"] for point in history if point is not current]
    average = baseline.get("historicalAverage")
    if not isinstance(average, (int, float)):
        average = sum(past) / len(past) if past else 0.0
    count = int(current["count"])
    if count > max(1.0, average * 1.5):
        direction = "Rising"
    elif count < average * 0.5:
        direction = "Falling"
    else:
        direction = "Steady"
    return {
        "direction": direction,
        "currentCount": count,
        "currentPeriod": str(current["period"]),
        "historicalAverage": round(float(average), 2),
        "summary": f"{count} public {'change' if count == 1 else 'changes'} in the latest period ({current['period']}), against a usual {average:.1f} a month.",
        "history": [{"period": str(point["period"]), "count": int(point["count"])} for point in history],
    }


def _by_source(timed: Sequence[tuple[datetime, str]], now: datetime) -> list[dict[str, Any]]:
    """For each source: public changes in the last 6 months, the 6 months before, and the latest one.

    Collection keeps records published in the last year (the team's retention
    rule), so the comparison is between the two halves of that year.
    """
    half_ago, year_ago = now - timedelta(days=182), now - timedelta(days=365)
    rows = []
    for source in sorted({label for _, label in timed}):
        dates = [date for date, label in timed if label == source]
        last, before = sum(1 for d in dates if d >= half_ago), sum(1 for d in dates if year_ago <= d < half_ago)
        rows.append({
            "source": source,
            "recent": last,
            "earlier": before,
            "change": "up" if last > before else "down" if last < before else "same",
            "latest": max(dates).date().isoformat(),
            "total": len(dates),
        })
    return sorted(rows, key=lambda row: (-row["recent"], -row["total"], row["source"]))


def stage(records: Sequence[Mapping[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    """How far along the records look. With ``now``, only recent records count as pre-launch kinds."""
    noun = "key records" if now is None else "records"
    preconditions = sum(
        1 for record in records
        if record.get("timeClass") == "precondition" and (now is None or is_recent(record, now))
    )
    if records and preconditions == len(records):
        summary = f"Early stage. Every one of the {len(records)} {noun} is a recent kind that usually comes before a launch, such as a regulatory approval or technical setup."
    elif preconditions:
        summary = f"Mixed. {preconditions} of {len(records)} {noun} are a recent kind that usually comes before a launch."
    elif records:
        summary = f"Unclear. 0 of {len(records)} {noun} are a recent kind that usually comes before a launch."
    else:
        summary = "Unclear. No records were selected."
    return {"preconditionRecords": preconditions, "keyRecords": len(records), "summary": summary}


def is_recent(record: Mapping[str, Any], now: datetime) -> bool:
    """Published in the last 12 months, or a listing without a publication date collected
    in the last 30 days that names a coming model year (such as NHTSA's 2027 models)."""
    published = _parse(str(record["publishedAt"]))
    if record.get("dated", True):
        return now - timedelta(days=365) <= published <= now + timedelta(days=1)
    years = [int(year) for year in re.findall(r"\b(20\d\d)\b", str(record.get("about") or ""))]
    return published >= now - timedelta(days=30) and any(year > now.year for year in years)


def watch_for(key_records: Sequence[Mapping[str, Any]]) -> list[str]:
    seen: list[str] = []
    for record in key_records:
        hint = WATCH_FOR.get(str(record.get("sourceId")))
        if hint and hint not in seen:
            seen.append(hint)
    return seen or ["Further public records from the same sources about the same subject"]


def time_class_label(time_class: str) -> str:
    return TIME_CLASS_LABELS.get(time_class, "")


def evidence_trend(evidence: Sequence[Mapping[str, Any]], now: datetime, months: int = 12) -> dict[str, Any]:
    """The activity trend from the report's own dated evidence.

    Each evidence item is one public change. Items whose only date is the
    collection time (catalogue listings) and items set aside as routine say
    nothing about when the company acted, so they are left out.
    """
    current_start = now - timedelta(days=30)
    timed = [
        (_parse(str(item["publishedAt"])), str(item.get("sourceLabel") or item.get("sourceId") or "Public records"))
        for item in evidence
        if item.get("dated", True) and item.get("status") != "Excluded as routine"
    ]
    dates = sorted(date for date, _ in timed)
    periods: list[tuple[int, int]] = []
    year, month = current_start.year, current_start.month
    for _ in range(months):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        periods.append((year, month))
    periods.reverse()
    history = [
        {"period": datetime(y, m, 1, tzinfo=timezone.utc).strftime("%b %Y"), "count": sum(1 for d in dates if (d.year, d.month) == (y, m) and d < current_start)}
        for y, m in periods
    ]
    count = sum(1 for d in dates if d >= current_start)
    history.append({"period": "Last 30 days", "count": count, "current": True})
    average = sum(point["count"] for point in history[:-1]) / months
    if count == 0 and average == 0:
        direction = "Quiet"
    elif count > max(1.0, average * 1.5):
        direction = "Rising"
    elif count < average * 0.5:
        direction = "Falling"
    else:
        direction = "Steady"
    since = f" The earliest dated record is from {dates[0]:%B %Y}." if dates else " No dated records yet."
    return {
        "direction": direction,
        "currentCount": count,
        "currentPeriod": "Last 30 days",
        "historicalAverage": round(average, 2),
        "datedChanges": len(dates),
        "firstDated": dates[0].date().isoformat() if dates else None,
        "summary": (
            f"{count} public {'change' if count == 1 else 'changes'} in the last 30 days, against a usual "
            f"{average:.1f} a month over the previous {months} months.{since}"
        ),
        "history": [{"period": str(point["period"]), "count": int(point["count"])} for point in history],
        "bySource": _by_source(timed, now),
        "byYear": [{"year": year, "count": sum(1 for d in dates if d.year == year)} for year in range(now.year - 5, now.year + 1)],
    }


# How much each part counts towards the evidence score. Records from different
# sources close together count most, as in the grouped signal strength.
EVIDENCE_WEIGHTS = {"together": 0.30, "volume": 0.15, "recency": 0.15, "sources": 0.15, "prelaunch": 0.15, "change": 0.10}


def evidence_score(evidence: Sequence[Mapping[str, Any]], trend: Mapping[str, Any], now: datetime) -> dict[str, Any]:
    """A 0-100 score from all of a company's evidence, for companies without a grouped signal.

    Same shape as the grouped signal strength, so every company gets a number.
    """
    recent = [
        (_parse(str(item["publishedAt"])), item) for item in evidence
        if item.get("status") != "Excluded as routine" and is_recent(item, now)
    ]
    # Listings of coming model years count as recent; the trend tables only count dated changes.
    listings = sum(1 for _, item in recent if not item.get("dated", True))
    last = len(recent)
    half_ago = now - timedelta(days=182)
    newer = sum(1 for date, item in recent if date >= half_ago)
    older = last - newer
    sources = sorted({str(item.get("sourceLabel") or item.get("sourceId")) for _, item in recent})
    days = (now - max(date for date, _ in recent)).days if recent else None
    together = _most_sources_within(recent, days=30)
    prelaunch = sum(1 for _, item in recent if item.get("timeClass") == "precondition")
    scores = {
        "together": min(100, max(0, together - 1) * 40),
        "volume": min(100, round(20 * math.log2(1 + last))),
        "recency": 0 if days is None else 100 if days <= 30 else max(0, round(100 * (365 - days) / 335)),
        "sources": min(100, 25 * len(sources)),
        "prelaunch": round(100 * prelaunch / len(recent)) if recent else 0,
        "change": round(50 + 50 * (newer - older) / last) if last else 0,
    }
    overall = round(sum(scores[key] * weight for key, weight in EVIDENCE_WEIGHTS.items()))
    details = {
        "together": ("Different sources close together", f"At most {together} different {'source' if together == 1 else 'sources'} changed within one 30-day window in the last 12 months" if together else "No recent changes"),
        "volume": ("Public changes in the last 12 months", f"{last} public {'change' if last == 1 else 'changes'}" + (f", including {listings} {'listing' if listings == 1 else 'listings'} of coming model years" if listings else "")),
        "recency": ("How recent", "No change in the last 12 months" if days is None else f"Latest change {days} days ago"),
        "sources": ("Different sources", f"{len(sources)} {'source' if len(sources) == 1 else 'sources'} changed in the last 12 months"),
        "prelaunch": ("Kinds that usually come before a launch", f"{prelaunch} of {len(recent)} recent changes"),
        "change": ("Last 6 months against the 6 before", f"{newer} in the last 6 months against {older} in the 6 months before"),
    }
    return {
        "name": "Evidence score",
        "overall": overall,
        "label": "Weak" if overall < 45 else "Medium" if overall < 70 else "Strong",
        "dimensions": [
            {"id": key, "label": details[key][0], "score": scores[key], "detail": details[key][1]} for key in EVIDENCE_WEIGHTS
        ],
    }


def _most_sources_within(items: Sequence[tuple[datetime, Mapping[str, Any]]], days: int) -> int:
    ordered = sorted(items, key=lambda pair: pair[0])
    best = 0
    for index, (start, _) in enumerate(ordered):
        window = {str(item.get("sourceLabel") or item.get("sourceId")) for date, item in ordered[index:] if date <= start + timedelta(days=days)}
        best = max(best, len(window))
    return best


def focus_records(evidence: Sequence[Mapping[str, Any]], now: datetime, limit: int = 12) -> list[Mapping[str, Any]]:
    """The records a forecast without a grouped signal rests on.

    Records repeated with the same wording (for example a run of identical
    filing notices) say little about any one project, so only the latest of
    each run is kept and marked with how many there were. Then the latest
    records are taken source by source, kinds that usually come before a
    launch first, so one busy source cannot fill the list. Records from the
    last 12 months come before older ones.
    """
    runs: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for item in evidence:
        if item.get("status") == "Excluded as routine":
            continue
        runs.setdefault((str(item.get("sourceId")), re.sub(r"\d+", "#", str(item.get("about") or "").casefold())), []).append(item)
    picked = []
    for members in runs.values():
        latest = max(members, key=lambda item: str(item["publishedAt"]))
        picked.append({**latest, "repeats": len(members)} if len(members) >= 3 else latest)
    by_source: dict[str, list[Mapping[str, Any]]] = {}
    for item in sorted(picked, key=lambda item: (is_recent(item, now), item.get("timeClass") == "precondition", item.get("repeats", 1) == 1, str(item["publishedAt"])), reverse=True):
        by_source.setdefault(str(item.get("sourceLabel") or item.get("sourceId")), []).append(item)
    chosen: list[Mapping[str, Any]] = []
    while len(chosen) < limit and any(by_source.values()):
        for queue in sorted(by_source.values(), key=lambda queue: str(queue[0]["publishedAt"]) if queue else "", reverse=True):
            if queue and len(chosen) < limit:
                chosen.append(queue.pop(0))
    return sorted(chosen, key=lambda item: (str(item["publishedAt"]), int(item.get("number") or 0)))


def rule_text(company: str, outlook: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """Fixed-rule outlook wording, used only when the local language model did not write it.

    The headline says that no forecast was written and why, instead of standing in for one.
    """
    trend = outlook["trend"]
    headline = f"No forecast written for {company}: {reason}"
    if outlook.get("hasSignal"):
        summary = f"The grouped records were labelled: {outlook['possibleProject']}."
    else:
        marks = "".join(f"[{number}]" for number in outlook.get("focusNumbers") or [])
        summary = f"No two independent sources changed within the same 30 days, so this outlook follows the longer trends by source and the latest records {marks}.".replace(" .", ".")
    likelihood = outlook["likelihood"]
    return {
        "headline": headline,
        "summary": summary,
        "likelihood": str(likelihood["meaning"]),
        "trend": f"{trend['direction']}. {trend['summary']}",
        "stage": str(outlook["stage"]["summary"]),
        "watchFor": list(outlook["watchFor"]),
        "caveat": str(outlook["caveat"]),
    }


def collecting_text(company: str) -> dict[str, Any]:
    """Status wording while a company's collection runs and none of its records has arrived."""
    return {
        "headline": f"Collecting public records for {company}",
        "summary": "No public records have arrived yet. The forecast, score and stage are written as soon as the first records are collected.",
        "likelihood": "Not scored yet: no records.",
        "trend": "No records yet.",
        "stage": "No records yet.",
        "watchFor": [],
        "caveat": "Nothing on this page is a forecast yet.",
        "source": "collecting",
    }


def forecast(outlook: Mapping[str, Any]) -> dict[str, str]:
    """The highlighted first-page box, built from the outlook text (model-written unless it fell back)."""
    text = outlook["text"]
    watch = f" Watch for: {text['watchFor'][0].rstrip('.')}." if text["watchFor"] else ""
    paragraph = " ".join(_sentence(part) for part in (text["summary"], text["likelihood"], text["trend"], f"Stage: {text['stage']}") if part) + watch
    return {"title": "Forecast at a glance", "headline": text["headline"], "paragraph": paragraph, "source": text["source"], "note": text.get("note", "")}


def _sentence(text: str) -> str:
    text = str(text).strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
