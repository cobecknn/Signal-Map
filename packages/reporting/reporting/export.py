"""Export an outlook report as Markdown or a self-contained HTML page."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from .narrative import CITATION_MARK


def score_band(outlook: Mapping[str, Any]) -> str:
    """The likelihood level with its score, for example "Moderate, 64/100"."""
    likelihood = outlook["likelihood"]
    score = likelihood.get("score")
    return f"{likelihood['band']}, {score}/100" if isinstance(score, (int, float)) else str(likelihood["band"])


def _score(value: Any) -> str:
    return "—" if value is None else f"{value}/100"


def _date(value: str) -> str:
    return value[:16].replace("T", " ") + " UTC" if value else "—"


def to_markdown(report: Mapping[str, Any]) -> str:
    outlook, scoring = report["outlook"], report["scoring"]
    trend, text = outlook["trend"], outlook["text"]
    lines = [
        f"# SignalMap outlook: {report['companyName']}",
        "",
        f"> {report['disclaimer']}",
        "",
        f"Generated {report['generatedAt']} · records published {report['windowStart'][:10]} to {report['windowEnd'][:10]} · {report.get('datasetLabel') or 'public records'}",
        "",
        *([f"**{report['provisional']}**", ""] if report.get("provisional") else []),
        "## Outlook",
        "",
        f"**{report['forecast']['headline']}**",
        "",
        report["forecast"]["paragraph"],
        "",
        f"- **Possible upcoming project:** {text['headline']}",
        f"- **Estimated likelihood:** {score_band(outlook)}. {text['likelihood']}",
        f"- **Activity trend:** {text['trend']}",
        f"- **Stage:** {text['stage']}",
        "",
        f"_{text['caveat']}{' ' + text['note'] if text.get('note') else ''}_",
        "",
        "**What to watch for next**",
        "",
        *[f"- {item}" for item in text["watchFor"]],
        "",
        "## Summary",
        "",
    ]
    for paragraph in report["narrativeParagraphs"]:
        lines += [paragraph, ""]

    lines += ["## Scoring", "", f"Overall {scoring['name'].lower()}: **{_score(scoring['overall'])}** ({scoring['label']})", ""]
    if scoring["dimensions"]:
        lines += ["| What is scored | Score | Why |", "|---|---|---|"]
        lines += [f"| {d['label']} | {_score(d['score'])} | {d['detail']} |" for d in scoring["dimensions"]]
        lines.append("")
    lines += [
        f"- Usual activity: {scoring['usualActivity'] or '—'}; now: {scoring['currentActivity'] or '—'}",
        f"- Records checked: {scoring['recordsChecked']}, set aside: {scoring['recordsSetAside']}, key records: {scoring['keyRecords']}",
        *[f"  - {bucket['reason']}: {bucket['count']}" for bucket in scoring["setAsideReasons"]],
        "",
    ]
    if trend.get("history"):
        lines += ["## Activity over time", "", "| Period | Public changes |", "|---|---|"]
        lines += [f"| {point['period']} | {point['count']} |" for point in trend["history"]]
        lines.append("")

    lines += ["## All evidence", ""]
    if report.get("recordCount", 0) > len(report["evidence"]):
        lines += [f"{report['recordCount']} collected records. Rows that came from one listing or one source response are listed as one item.", ""]
    if report.get("descriptionMode") == "language model":
        lines += ["Descriptions were written by a local language model from each record; the record's own text is shown next to it.", ""]
    lines += [
        "| # | Published | First seen by SignalMap | Source | Description | Record text | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in report["evidence"]:
        about = item["about"].replace("|", "\\|")
        description = _description(item).replace("|", "\\|")
        lines.append(
            f"| {item['number']} | {_published(item)} | {_date(item['firstSeenAt'])} | {item['sourceLabel']} | {description} | {about} | {item['status']} |"
        )
    lines += ["", "**Links to the original records**", ""]
    lines += [f"{item['number']}. <{item['sourceUrl']}>" for item in report["evidence"]]
    lines.append("")

    for cluster in report["clusters"]:
        lines += ["## Why the key records were grouped", "", f"Records {', '.join(str(n) for n in cluster['citationNumbers'])}, {cluster['dateRange']}.", ""]
        lines += [f"- {reason}" for reason in cluster["reasons"]]
        lines.append("")
    if outlook["notClaimed"]:
        lines += ["## What the evidence does not establish", ""]
        lines += [f"- {item}" for item in outlook["notClaimed"]]
        lines.append("")
    lines += ["---", "", f"_{report['disclaimer']}_", ""]
    return "\n".join(lines)


def to_html(report: Mapping[str, Any]) -> str:
    outlook, scoring = report["outlook"], report["scoring"]
    trend = outlook["trend"]
    title = f"SignalMap outlook: {report['companyName']}"
    paragraphs = "".join(f"<p>{_linked(paragraph)}</p>" for paragraph in report["narrativeParagraphs"])
    text = outlook["text"]
    watch = "".join(f"<li>{escape(item)}</li>" for item in text["watchFor"])

    dimensions = "".join(
        f"<tr><td>{escape(d['label'])}</td><td class=num>{_score(d['score'])}</td>"
        f'<td><span class=bar><i style="width:{d["score"] or 0}%"></i></span></td><td>{escape(d["detail"])}</td></tr>'
        for d in scoring["dimensions"]
    )
    dimension_table = f"<table><thead><tr><th>What is scored</th><th>Score</th><th></th><th>Why</th></tr></thead><tbody>{dimensions}</tbody></table>" if dimensions else ""
    buckets = "".join(f"<li>{escape(b['reason'])}: {b['count']}</li>" for b in scoring["setAsideReasons"])

    peak = max([point["count"] for point in trend.get("history") or []] + [1])
    history = "".join(
        f'<div class=col><span class=v>{point["count"]}</span><span class=b style="height:{point["count"] / peak * 100:.0f}%"></span><span class=p>{escape(point["period"])}</span></div>'
        for point in trend.get("history") or []
    )
    history_block = f"<h2>Activity over time</h2><div class=chart role=img aria-label=\"{escape(trend['summary'], quote=True)}\">{history}</div>" if history else ""

    rows = "".join(
        f'<tr id="source-{item["number"]}"{" class=key" if item["keyRecord"] else ""}><td class=num>{item["number"]}</td>'
        f'<td>{escape(_published(item))}</td><td>{escape(_date(item["firstSeenAt"]))}</td>'
        f'<td>{escape(item["sourceLabel"])}<div class=meta>{escape(item["technicalLabel"])}</div></td>'
        f'<td>{escape(_description(item))}{_record_text(item)}<div class=meta>{escape(", ".join(item["topics"]))}{" · " + escape(item["timing"]) if item["timing"] else ""}</div></td>'
        f'<td>{escape(item["status"])}</td>'
        f'<td><a href="{escape(item["sourceUrl"], quote=True)}" rel="noreferrer">Original</a><div class=meta>{escape(item["sourceRecordId"])}</div>{_members(item)}</td></tr>'
        for item in report["evidence"]
    )
    clusters = "".join(
        f"<h2>Why the key records were grouped</h2><p>Records {' '.join(f'<a href=#source-{n}>[{n}]</a>' for n in c['citationNumbers'])} · {escape(c['dateRange'])}</p>"
        f"<ul>{''.join(f'<li>{escape(r)}</li>' for r in c['reasons'])}</ul>"
        for c in report["clusters"]
    )
    not_claimed = ""
    if outlook["notClaimed"]:
        not_claimed = "<h2>What the evidence does not establish</h2><ul>" + "".join(f"<li>{escape(i)}</li>" for i in outlook["notClaimed"]) + "</ul>"
    disclaimer = escape(report["disclaimer"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>
body{{font:15px/1.55 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1d232b;background:#fff}}
h1{{font-size:1.6rem;margin-bottom:.25rem}} h2{{font-size:1.1rem;margin-top:2.2rem}}
.meta{{color:#5b6573;font-size:.8rem}} .disclaimer{{border-left:4px solid #b26b00;background:#fff7e8;padding:.75rem 1rem}}
.outlook{{border:1px solid #d5d9df;border-radius:8px;padding:1rem 1.25rem;background:#f6f8fb}} .outlook dt{{font-weight:700;margin-top:.5rem}} .outlook dd{{margin:0}}
.band{{display:inline-block;padding:.1rem .5rem;border-radius:99px;background:#1d4ed8;color:#fff;font-size:.8rem;font-weight:700}}
table{{border-collapse:collapse;width:100%;font-size:.88rem}} th,td{{border-bottom:1px solid #e3e6ea;padding:.45rem .4rem;text-align:left;vertical-align:top}}
th{{background:#f1f3f6}} td.num{{white-space:nowrap}} tr.key td:first-child{{border-left:3px solid #1d4ed8}}
.bar{{display:inline-block;width:7rem;height:.5rem;background:#e3e6ea;border-radius:4px;overflow:hidden}} .bar i{{display:block;height:100%;background:#1d4ed8}}
.chart{{display:flex;align-items:flex-end;gap:.5rem;height:8rem;border-bottom:1px solid #c9ced6;padding-top:1.2rem}}
.col{{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;position:relative}}
.col .b{{width:70%;background:#94a3b8;min-height:2px}} .col:last-child .b{{background:#1d4ed8}} .col .v{{font-size:.75rem}} .col .p{{position:absolute;bottom:-1.4rem;font-size:.75rem;color:#5b6573}}
sup a{{text-decoration:none}} td{{word-break:break-word}}
@media print{{a{{color:inherit}} .no-print{{display:none}}}}
</style></head><body>
<h1>{escape(title)}</h1>
<p class="meta">Generated {escape(report["generatedAt"])} · records published {escape(report["windowStart"][:10])} to {escape(report["windowEnd"][:10])} · {escape(report.get("datasetLabel") or "public records")}</p>
{f'<p class="disclaimer"><strong>{escape(report["provisional"])}</strong></p>' if report.get("provisional") else ""}
<p class="disclaimer"><strong>Estimate, not advice.</strong> {disclaimer}</p>
<section class="outlook"><dl>
<dt>Possible upcoming project</dt><dd>{escape(text["headline"])}</dd>
<dt>Estimated likelihood</dt><dd><span class="band">{escape(score_band(outlook))}</span> {escape(text["likelihood"])}</dd>
<dt>Activity trend</dt><dd>{escape(text["trend"])}</dd>
<dt>Stage</dt><dd>{escape(text["stage"])}</dd>
<dt>What to watch for next</dt><dd><ul>{watch}</ul></dd>
</dl><p class="meta">{escape(text["caveat"] + (" " + text["note"] if text.get("note") else ""))}</p></section>
<h2>Summary</h2>{paragraphs}
<h2>Scoring</h2><p>Overall {escape(scoring["name"].lower())} <strong>{_score(scoring["overall"])}</strong> ({escape(scoring["label"])})</p>
{dimension_table}
<p class="meta">Usual activity: {escape(scoring["usualActivity"] or "—")} · now: {escape(scoring["currentActivity"] or "—")} · {scoring["recordsChecked"]} records checked, {scoring["recordsSetAside"]} set aside, {scoring["keyRecords"]} key records</p>
<ul class="meta">{buckets}</ul>
{history_block}
<h2>All evidence ({len(report["evidence"])} records)</h2>
<table><thead><tr><th>#</th><th>Published</th><th>First seen</th><th>Source</th><th>Description</th><th>Status</th><th>Record</th></tr></thead><tbody>{rows}</tbody></table>
{clusters}{not_claimed}
<p class="disclaimer">{disclaimer}</p>
<p class="meta no-print">Use your browser's Print command to save this report as a PDF.</p>
</body></html>
"""


def _linked(paragraph: str) -> str:
    return CITATION_MARK.sub(
        lambda match: f'<sup><a href="#source-{match.group(1)}">[{match.group(1)}]</a></sup>',
        escape(paragraph),
    )


def _description(item: Mapping[str, Any]) -> str:
    """The model's description when there is one, otherwise the record's own text."""
    return str(item.get("description") or item["about"])


def _record_text(item: Mapping[str, Any]) -> str:
    if item.get("descriptionSource") != "language model":
        return ""
    return f'<div class=meta>Written by a local language model. Record text: {escape(item["about"])}</div>'


def _members(item: Mapping[str, Any]) -> str:
    records = item.get("records") or []
    if len(records) < 2:
        return ""
    rows = "".join(f"<li>{escape(member['title'] or member['about'])}</li>" for member in records)
    return f"<details><summary>{len(records)} records</summary><ul>{rows}</ul></details>"


def _published(item: Mapping[str, Any]) -> str:
    return f"{_date(item['publishedAt'])} (collected)" if item.get("dated") is False else _date(item["publishedAt"])
