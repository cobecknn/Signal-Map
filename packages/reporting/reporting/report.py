"""Turn an investigation into a CompanyTimeline outlook report (slice 6).

The report follows the CompanyTimeline contract in
docs/contracts/interface-contracts.md and adds the evidence list, the scoring
and an outlook: the activity trend and the possible upcoming project. Every
narrative paragraph cites numbered records, every record links to the
original public source, and every report carries the disclaimer.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from .changes import change_key, is_undated
from .describe import EvidenceDescriber, RecordTextDescriber
from .narrative import (
    NarrativeWriter,
    RuleNarrativeWriter,
    check_narrative,
    paragraphs_of,
)
from .outlook import (
    build_outlook,
    collecting_text,
    evidence_score,
    evidence_trend,
    focus_records,
    forecast,
    is_recent,
    likelihood,
    rule_text,
    stage,
    time_class_label,
    watch_for,
)

REPORT_VERSION = "company-outlook-2.2.0"

DISCLAIMER = (
    "SignalMap estimates possible company activity from public records. It is not "
    "financial, legal or investment advice, and nothing here is a confirmed company "
    "announcement. Records that appear together may be unrelated, and the absence of a "
    "record proves nothing. Check each cited record before relying on it."
)


def build_report(
    investigation: Mapping[str, Any],
    *,
    writer: NarrativeWriter | None = None,
    describer: EvidenceDescriber | None = None,
    signal_strength: Mapping[str, Any] | None = None,
    topic: str = "",
    generated_at: datetime | None = None,
    provisional: str = "",
    coverage: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Build the report from an investigation response.

    ``signal_strength`` fills in scoring when the investigation has none
    (the cached snapshot keeps its score in the discovery ranking).
    ``provisional`` is set while a collection for the company is still running
    (for example "Provisional: collection still running (9 of 10 checks)"):
    the report is written from the records so far and says so. With no
    records yet there is nothing to forecast, and the report says it is collecting.
    ``coverage`` lists the sources checked for the company and what each found.
    ``describer`` writes a plain-English description for each record; any
    record it leaves out is described by its own text.
    """
    key_records = _sorted(investigation.get("events") or [])
    all_records = _sorted(investigation.get("allEvents") or key_records)
    key_ids = {str(record["eventId"]) for record in key_records}
    listed = {str(record["eventId"]) for record in all_records}
    missing = [record for record in key_records if str(record["eventId"]) not in listed]
    if missing:
        all_records = _sorted([*all_records, *missing])

    # Rows returned together by one source response (for example every model in one
    # NHTSA make lookup) are one piece of evidence, not one per row.
    evidence = _numbered(_grouped([_evidence(0, record, key_ids) for record in all_records]))
    describer = describer or RecordTextDescriber()
    descriptions = describer.describe(str(investigation["company"]["name"]), evidence) if evidence else {}
    for item in evidence:
        written = descriptions.get(item["number"])
        item["description"] = written or item["about"]
        item["descriptionSource"] = "language model" if written else "record text"
    numbers = {member["obsId"]: item["number"] for item in evidence for member in item["records"]}
    key_evidence = [item for item in evidence if item["keyRecord"]]
    strength = investigation.get("signalStrength") or signal_strength
    company = investigation["company"]
    now = generated_at or datetime.now(timezone.utc)
    for item in evidence:
        if item["timing"] and not is_recent(item, now):
            # An old record of a pre-launch kind (a 1988 domain registration) says nothing about a coming launch.
            item["timing"] = "is more than a year old, so it does not point to a coming launch"
    outlook = build_outlook(investigation, key_records, strength)
    # The trend comes from every dated record in the report, not only the collection window.
    outlook["trend"] = evidence_trend(evidence, now)
    # Every company gets a score: without a grouped signal it comes from all its evidence.
    collecting = bool(provisional) and not evidence
    if not isinstance((strength or {}).get("overall"), (int, float)) and not collecting:
        strength = evidence_score(evidence, outlook["trend"], now)
        outlook["likelihood"] = likelihood(strength)
    # Without a grouped signal the forecast rests on the latest distinct records, source by source.
    focus = key_evidence or focus_records(evidence, now)
    if not key_evidence:
        outlook["stage"] = stage(focus, now)
        outlook["watchFor"] = watch_for(focus)
        outlook["focusNumbers"] = [item["number"] for item in focus]
    outlook["coverage"] = [dict(row) for row in coverage]

    name = str(company["name"])
    writer = writer or RuleNarrativeWriter()
    if collecting:
        # Partial records: no forecast yet, and the model is not asked.
        outlook["likelihood"] = {"band": "Collecting", "score": None, "meaning": "Not scored until collection finishes."}
        outlook["text"] = collecting_text(name)
    else:
        # Every sentence of the outlook is written by the local model from the computed facts;
        # fixed wording is only the fallback, and the report says when it was used.
        text, reason = (None, "no public records have been collected yet")
        if evidence:
            text, reason = (None, "no local language model is configured")
            if hasattr(writer, "outlook_text"):
                text, reason = writer.outlook_text(name, outlook, focus, evidence)
        outlook["text"] = {**text, "source": "language model"} if text else {
            **rule_text(name, outlook, reason), "source": "rules",
            "note": f"Written from fixed rules because {reason}.",
        }
    if evidence:
        narrative = writer.write(investigation, focus, outlook)
        check_narrative(narrative, evidence)
    else:
        narrative = f"SignalMap has not collected any public records for {company['name']} yet. Run a collection to check the public sources."

    dates = [item["publishedAt"] for item in evidence] or [_iso(now)]
    return {
        "profileId": str(company["id"]),
        "companyName": str(company["name"]),
        "topic": topic or outlook["possibleProject"] or outlook["text"]["headline"],
        "generatedAt": _iso(now),
        "windowStart": min(dates),
        "windowEnd": max(dates),
        "outlook": outlook,
        "forecast": forecast(outlook),
        "narrative": narrative,
        "narrativeParagraphs": paragraphs_of(narrative),
        "narrativeMode": writer.mode if evidence and not collecting else "rules",
        "collecting": collecting,
        "provisional": provisional if evidence else "",
        "descriptionMode": describer.mode if evidence else "record text",
        "mode": str(investigation.get("mode") or "live"),
        "scoring": {
            **_scoring(investigation, strength),
            "usualActivity": f"About {outlook['trend']['historicalAverage']:.1f} public changes a month over the previous 12 months",
            "currentActivity": f"{outlook['trend']['currentCount']} in the last 30 days",
        },
        "clusters": [_cluster(investigation, key_records, numbers, strength)] if key_records else [],
        "evidence": evidence,
        "recordCount": sum(len(item["records"]) for item in evidence),
        "citations": [
            {"number": item["number"], "obsId": item["obsId"], "sourceUrl": item["sourceUrl"], "observedAt": item["publishedAt"]}
            for item in evidence
        ],
        "disclaimer": _disclaimer(investigation),
        "datasetLabel": str(investigation.get("datasetLabel") or ""),
        "reportVersion": REPORT_VERSION,
    }


def _sorted(records: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(records, key=lambda record: (str(record["officialPublishedAt"]), str(record["eventId"])))


def _evidence(number: int, record: Mapping[str, Any], key_ids: set[str]) -> dict[str, Any]:
    analysis = record.get("analysis") or {}
    subject = record.get("subject") or {}
    noise = analysis.get("noiseFilter") or {}
    excluded = noise.get("kept") is False
    time_class = str(record.get("timeClass") or "")
    key = str(record["eventId"]) in key_ids
    return {
        "number": number,
        "obsId": str(record["eventId"]),
        "publishedAt": str(record["officialPublishedAt"]),
        "firstSeenAt": str(record.get("sourceFirstSeenAt") or ""),
        "sourceId": str(record["sourceId"]),
        "sourceLabel": str(analysis.get("sourceLabel") or record["sourceId"]),
        "technicalLabel": str(analysis.get("technicalLabel") or ""),
        "title": str(subject.get("title") or ""),
        "about": _first_claim(record),
        "topics": [str(topic) for topic in subject.get("topics") or []],
        "timeClass": time_class,
        "timing": time_class_label(time_class),
        "keyRecord": key,
        "status": "Excluded as routine" if excluded else "Key record" if key else "Supporting record",
        "statusReasons": [str(reason) for reason in analysis.get("retentionReasons") or []],
        "sourceRecordId": str(record.get("sourceRecordId") or ""),
        "sourceUrl": str(record["sourceRecordUrl"]),
        "rawContentHash": str((record.get("evidence") or {}).get("rawContentHash") or ""),
    }


def _grouped(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge rows that are one public change (see ``changes``) into one evidence item."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for item in items:
        groups.setdefault(change_key(item["sourceId"], item["sourceUrl"], item["publishedAt"], item["firstSeenAt"]), []).append(item)
    merged = []
    for members in groups.values():
        dated = not is_undated(members[0]["publishedAt"], members[0]["firstSeenAt"])
        if len(members) == 1:
            merged.append({**members[0], "dated": dated, "records": [_member(members[0])]})
            continue
        lead = next((member for member in members if member["keyRecord"]), members[0])
        common, names = _common_words([member["title"] or member["about"] for member in members])
        shown = ", ".join(names[:12]) + (f" and {len(names) - 12} more" if len(names) > 12 else "")
        shown = f"{common}: {shown}" if common else shown
        statuses = {member["status"] for member in members}
        status = "Key record" if "Key record" in statuses else "Excluded as routine" if statuses == {"Excluded as routine"} else "Supporting record"
        merged.append({
            **lead,
            "publishedAt": min(member["publishedAt"] for member in members),
            "firstSeenAt": min((member["firstSeenAt"] for member in members if member["firstSeenAt"]), default=""),
            "title": f"{len(members)} {lead['sourceLabel']} records",
            "about": (
                f"{lead['sourceLabel']} lists {len(members)} records, published together: {shown}." if dated else
                f"{lead['sourceLabel']} lists {len(members)} records in one listing collected on {lead['publishedAt'][:10]}: {shown}."
            ),
            "dated": dated,
            "topics": sorted({topic for member in members for topic in member["topics"]}),
            "keyRecord": status == "Key record",
            "status": status,
            "statusReasons": sorted({reason for member in members for reason in member["statusReasons"]}),
            "records": [_member(member) for member in members],
        })
    return sorted(merged, key=lambda item: (item["publishedAt"], item["obsId"]))


def _common_words(names: Sequence[str]) -> tuple[str, list[str]]:
    """Split shared leading words off ("2027 Chevrolet Tahoe listed", ...) and drop shared trailing ones."""
    words = [name.split() for name in names]
    lead = 0
    while all(len(w) > lead + 1 for w in words) and len({w[lead] for w in words}) == 1:
        lead += 1
    tail = 0
    while all(len(w) > lead + tail + 1 for w in words) and len({w[-1 - tail] for w in words}) == 1:
        tail += 1
    rest = [" ".join(w[lead : len(w) - tail]) for w in words]
    return " ".join(words[0][:lead]), rest


def _member(item: Mapping[str, Any]) -> dict[str, Any]:
    keys = ("obsId", "title", "about", "status", "keyRecord", "sourceRecordId", "sourceUrl", "rawContentHash")
    return {key: item[key] for key in keys}


def _numbered(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**item, "number": number} for number, item in enumerate(items, start=1)]


def _first_claim(record: Mapping[str, Any]) -> str:
    claims = (record.get("evidence") or {}).get("observedClaims") or []
    if claims:
        return str(claims[0]["text"])
    return str((record.get("subject") or {}).get("summary") or "")


def _scoring(investigation: Mapping[str, Any], strength: Mapping[str, Any] | None) -> dict[str, Any]:
    baseline = investigation.get("baseline") or {}
    filtering = investigation.get("filtering") or {}
    correlation = investigation.get("correlation") or {}
    return {
        "name": str((strength or {}).get("name") or "Signal strength"),
        "overall": (strength or {}).get("overall"),
        "label": str((strength or {}).get("label") or "Not scored"),
        "dimensions": [
            {"label": str(d["label"]), "score": d.get("score"), "detail": str(d.get("detail") or "")}
            for d in (strength or {}).get("dimensions") or []
        ],
        "groupingStrength": str(correlation.get("strength") or ""),
        "groupingExplanation": str(correlation.get("explanation") or ""),
        "usualActivity": str(baseline.get("typicalLabel") or ""),
        "currentActivity": str(baseline.get("currentLabel") or ""),
        "recordsChecked": filtering.get("checked"),
        "recordsSetAside": filtering.get("filtered"),
        "keyRecords": filtering.get("retained"),
        "setAsideReasons": [
            {"reason": str(bucket["reason"]), "count": bucket["count"]}
            for bucket in filtering.get("buckets") or []
        ],
    }


def _cluster(
    investigation: Mapping[str, Any],
    key_records: Sequence[Mapping[str, Any]],
    numbers: Mapping[str, int],
    strength: Mapping[str, Any] | None,
) -> dict[str, Any]:
    correlation = investigation.get("correlation") or {}
    interpretation = investigation.get("interpretation") or {}
    dates = [str(record["officialPublishedAt"]) for record in key_records]
    overall = (strength or {}).get("overall")
    return {
        "theme": str(interpretation.get("title") or investigation.get("headline") or ""),
        "signals": [str(record["eventId"]) for record in key_records],
        "citationNumbers": list(dict.fromkeys(numbers[str(record["eventId"])] for record in key_records)),
        "strength": round(float(overall) / 100, 2) if isinstance(overall, (int, float)) else None,
        "dateRange": f"{dates[0][:10]} to {dates[-1][:10]}",
        "reasons": [str(reason) for reason in correlation.get("reasons") or []],
    }


def _disclaimer(investigation: Mapping[str, Any]) -> str:
    extra = str(investigation.get("disclaimer") or "").strip()
    return f"{DISCLAIMER} {extra}".strip() if extra else DISCLAIMER


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
