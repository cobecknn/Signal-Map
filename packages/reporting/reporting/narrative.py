"""Narrative writers for SignalMap outlook reports.

A writer turns the investigation, its key records and the outlook into a
short narrative. Each paragraph must cite records inline as [1], [2] and so
on. The rule writer needs no network. The LLM writer wraps any
text-completion function, so tests can pass a stub and no provider SDK is
required here.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

CITATION_MARK = re.compile(r"\[(\d+)\]")


class NarrativeWriter(Protocol):
    mode: str

    def write(
        self,
        investigation: Mapping[str, Any],
        key_records: Sequence[Mapping[str, Any]],
        outlook: Mapping[str, Any],
    ) -> str: ...


def check_narrative(narrative: str, evidence: Sequence[Mapping[str, Any]]) -> None:
    """Raise ValueError unless every paragraph cites only known records."""
    valid = {int(item["number"]) for item in evidence}
    paragraphs = paragraphs_of(narrative)
    if not paragraphs:
        raise ValueError("narrative is empty")
    for paragraph in paragraphs:
        cited = {int(number) for number in CITATION_MARK.findall(paragraph)}
        if not cited:
            raise ValueError("every narrative paragraph must cite at least one record")
        if not cited <= valid:
            raise ValueError(f"narrative cites unknown records: {sorted(cited - valid)}")


def paragraphs_of(narrative: str) -> list[str]:
    return [part.strip() for part in narrative.split("\n\n") if part.strip()]


class RuleNarrativeWriter:
    """Fixed-rule narrative built only from observed claims, scores and the rule explanation."""

    mode = "rules"

    def write(
        self,
        investigation: Mapping[str, Any],
        key_records: Sequence[Mapping[str, Any]],
        outlook: Mapping[str, Any],
    ) -> str:
        company = str(investigation["company"]["name"])
        marks = "".join(f"[{record['number']}]" for record in key_records)
        if not outlook.get("hasSignal", True):
            return _no_signal_narrative(company, key_records, outlook, marks)

        project = _lower_first(str(outlook.get("possibleProject") or "an unannounced project").rstrip("."))
        project = re.sub(r"^possible\s+", "", project)
        likelihood = outlook.get("likelihood") or {}
        band = str(likelihood.get("band") or "Not scored")
        if likelihood.get("score") is None:
            estimate = f"These records may point to {company} preparing {project}, but there is not enough scoring to estimate how likely that is"
        else:
            estimate = f"SignalMap estimates a {band.lower()} chance ({likelihood['score']}/100) that {company} is preparing {project}"
        trend = outlook.get("trend") or {}
        stage = outlook.get("stage") or {}
        outlook_paragraph = " ".join(
            part for part in (
                _cited(estimate, marks),
                _sentence(f"Activity is {str(trend['direction']).lower()}: {trend['summary']}") if trend.get("currentCount") is not None else "",
                stage.get("summary", ""),
            ) if part
        )

        sources = sorted({str(record["sourceLabel"]) for record in key_records})
        first, last = key_records[0]["publishedAt"][:10], key_records[-1]["publishedAt"][:10]
        span = f"on {first}" if first == last else f"between {first} and {last}"
        record_word = "record" if len(key_records) == 1 else "records"
        source_word = "source" if len(sources) == 1 else "different public sources"
        observed = " ".join(_cited(record["about"], f"[{record['number']}]") for record in key_records)
        evidence_paragraph = (
            f"The estimate rests on {len(key_records)} key {record_word} from {len(sources)} "
            f"{source_word}, recorded {span}. {observed}"
        )

        paragraphs = [outlook_paragraph, evidence_paragraph]
        interpretation = investigation.get("interpretation") or {}
        explanation = _text(interpretation.get("summary"))
        alternatives = [str(item).rstrip(".") for item in outlook.get("alternatives") or []]
        if explanation or alternatives:
            reading = _cited(explanation, marks) if explanation else ""
            other = _cited("Other explanations SignalMap cannot rule out: " + "; ".join(_lower_first(item) for item in alternatives), marks) if alternatives else ""
            paragraphs.append(" ".join(part for part in (reading, other) if part))
        return "\n\n".join(paragraphs)


def _no_signal_narrative(
    company: str, records: Sequence[Mapping[str, Any]], outlook: Mapping[str, Any], marks: str
) -> str:
    trend, likelihood = outlook.get("trend") or {}, outlook.get("likelihood") or {}
    score = likelihood.get("score")
    opening = (
        f"No two independent public sources changed within the same 30 days for {company}, so this outlook "
        "rests on the longer trends and the latest records. "
    ) + _cited(f"Evidence score: {score}/100 ({likelihood.get('band')})" if score is not None else "Not scored", marks)
    if trend.get("currentCount") is not None:
        opening += " " + _sentence(f"Activity is {str(trend['direction']).lower()}: {trend['summary']}")
    latest = " ".join(_cited(f"{_when(record)}, {record['sourceLabel']}: {record['about']}", f"[{record['number']}]") for record in records)
    return f"{opening}\n\nThe records this outlook rests on are: {latest}"


class LlmNarrativeWriter:
    """Ask a language model for the narrative, falling back to rules if it misbehaves.

    ``complete`` takes a prompt and returns the model's text. Wire a real
    client in the API layer; pass a stub in tests.
    """

    def __init__(
        self,
        complete: Callable[[str], str],
        *,
        fallback: NarrativeWriter | None = None,
    ) -> None:
        self._complete = complete
        self._fallback = fallback or RuleNarrativeWriter()
        self.mode = "llm"

    def outlook_text(
        self,
        company: str,
        outlook: Mapping[str, Any],
        records: Sequence[Mapping[str, Any]],
        evidence: Sequence[Mapping[str, Any]],
    ) -> tuple[dict[str, Any] | None, str]:
        return write_outlook_text(self._complete, company, outlook, records, evidence)

    def write(
        self,
        investigation: Mapping[str, Any],
        key_records: Sequence[Mapping[str, Any]],
        outlook: Mapping[str, Any],
    ) -> str:
        prompt = build_prompt(investigation, key_records, outlook)
        for _ in range(2):
            try:
                narrative = self._complete(prompt).strip()
                check_narrative(narrative, key_records)
            except ValueError as error:
                # Ask once more, saying what was wrong with the first answer.
                prompt = f"{build_prompt(investigation, key_records, outlook)}\n\nYour previous answer was not used because {error}. Answer again."
                continue
            except Exception:  # noqa: BLE001 - an unreachable model falls back to rules
                break
            self.mode = "llm"
            return narrative
        self.mode = f"{self._fallback.mode} (language model fallback)"
        return self._fallback.write(investigation, key_records, outlook)


VAGUE_WORDS = re.compile(r"\b(possible|activity|activities|operations?|something|various)\b", re.IGNORECASE)
OUTLOOK_FIELDS = ("headline", "summary", "likelihood", "trend", "stage", "watchFor", "caveat")


def write_outlook_text(
    complete: Callable[[str], str],
    company: str,
    outlook: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
    evidence: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    """Ask the model to write every sentence of the outlook from computed facts.

    Returns the text, or None and the reason when the model is unreachable or
    its answer breaks the rules (vague headline, no company name, numbers that
    do not match the facts, unknown citations). The report then uses the
    fixed-rule wording and says so.
    """
    prompt = build_outlook_prompt(company, outlook, records)
    for _ in range(2):
        try:
            answer = complete(prompt).strip()
        except Exception as error:  # noqa: BLE001 - any model failure falls back to rules
            return None, f"the local language model could not be used ({error})"
        text, problem = _read_outlook_answer(answer, company, outlook, records)
        if text is not None:
            return text, ""
        # Ask once more, saying what was wrong with the first answer.
        prompt = f"{build_outlook_prompt(company, outlook, records)}\n\nYour previous answer was not used because {problem}. Fix that and answer again with the JSON object only."
    if problem == "it was not one JSON object":
        return None, "the local language model did not answer in the expected format"
    return None, f"the local language model's answer was not used ({problem})"


def _read_outlook_answer(
    answer: str, company: str, outlook: Mapping[str, Any], records: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, Any] | None, str]:
    try:
        text = json.loads(answer[answer.index("{") : answer.rindex("}") + 1])
    except ValueError:
        return None, "it was not one JSON object"
    if not isinstance(text, dict) or any(not text.get(field) for field in OUTLOOK_FIELDS):
        return None, "a part of the outlook was missing"
    text = {field: text[field] for field in OUTLOOK_FIELDS}
    watch = text["watchFor"] if isinstance(text["watchFor"], list) else [text["watchFor"]]
    text["watchFor"] = [str(item).strip() for item in watch if str(item).strip()][:4]
    for field in ("headline", "summary", "likelihood", "trend", "stage", "caveat"):
        text[field] = str(text[field]).strip()
    problem = _outlook_problem(company, outlook, text, records)
    if problem:
        return None, problem
    text["headline"] = text["headline"].rstrip(".")
    return text, ""


# Stage wording that only fits when records that usually come before a launch were found.
LATE_STAGE_WORDS = re.compile(r"\b(advanced|late|final|nearing|imminent|close to (?:a )?launch|about to launch)\b", re.IGNORECASE)


def _outlook_problem(company: str, outlook: Mapping[str, Any], text: Mapping[str, Any], records: Sequence[Mapping[str, Any]]) -> str:
    headline = text["headline"]
    if len(headline) > 200 or "[" in headline or company.split()[0].casefold() not in headline.casefold():
        return "the headline did not name the company in one sentence"
    if VAGUE_WORDS.search(headline.replace(company, "")):
        return "the headline was vague"
    cited = {int(number) for number in CITATION_MARK.findall(text["summary"])}
    if not cited or not cited <= {int(item["number"]) for item in records}:
        return "the summary did not cite only the numbered records listed"
    routine = {int(item["number"]) for item in records if item.get("repeats")}
    if cited & routine and len(routine) < len(records):
        return "the summary cited a routine filing that repeats with the same wording as evidence"
    if not text["watchFor"]:
        return "nothing to watch for was given"
    # The sentences must carry the computed facts, not new numbers.
    score = (outlook.get("likelihood") or {}).get("score")
    if isinstance(score, (int, float)) and str(score) not in text["likelihood"]:
        return "the likelihood did not use the computed score"
    trend = outlook.get("trend") or {}
    if trend.get("currentCount") is not None and not _mentions(text["trend"], trend["currentCount"]):
        return "the trend did not use the computed count"
    stage = outlook.get("stage") or {}
    if stage.get("keyRecords") and not _mentions(text["stage"], stage["preconditionRecords"]):
        return "the stage did not use the computed record counts"
    if not stage.get("preconditionRecords") and LATE_STAGE_WORDS.search(text["stage"]):
        return "the stage called it far along although none of the records is a kind that usually comes before a launch"
    return ""


NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def _mentions(text: str, number: int) -> bool:
    """True when the text gives the number as digits or as a word ("1", "one"; "0", "no", "none")."""
    words = {str(number)}
    if 0 <= number < len(NUMBER_WORDS):
        words.add(NUMBER_WORDS[number])
    if number == 0:
        words |= {"no", "none"}
    found = set(re.findall(r"[a-z]+|\d+", text.casefold()))
    return bool(words & found)


def build_outlook_prompt(company: str, outlook: Mapping[str, Any], records: Sequence[Mapping[str, Any]]) -> str:
    lines = "\n".join(
        f"[{record['number']}] {record['sourceLabel']}, {_when(record, 'published ')}: {record['about']}"
        + (f" (this {'record' if record['timing'].startswith('is more than') else 'kind of record'} {record['timing']})" if record.get("timing") else "")
        + (f" (the latest of {record['repeats']} records with the same wording; a routine filing, not evidence of a specific product)" if record.get("repeats") else "")
        for record in records
    )
    likelihood, trend, stage = outlook.get("likelihood") or {}, outlook.get("trend") or {}, outlook.get("stage") or {}
    score = likelihood.get("score")
    signal = (
        "These key records come from different public sources around the same time."
        if outlook.get("hasSignal") else
        "No two independent sources changed in the same 30 days. Base the forecast on the trends by source over "
        "the last 12 months and on the records below (the latest distinct records, source by source), and "
        "present it as a lower-confidence estimate."
    )
    by_source = "\n".join(
        f"- {row['source']}: {row['recent']} public changes in the last 6 months, {row['earlier']} in the 6 months before, latest {row['latest']}"
        for row in trend.get("bySource") or []
    ) or "- none"
    by_year = ", ".join(f"{row['year']}: {row['count']}" for row in trend.get("byYear") or [])
    score_name = "Signal strength" if outlook.get("hasSignal") else "Evidence score (from all collected records)"
    facts = (
        f"{score_name}: {score}/100 ({likelihood.get('band')})" if isinstance(score, (int, float)) else f"{score_name}: not scored"
    ) + (
        f"\nPublic changes in the last 30 days: {trend.get('currentCount')}; usual per month over the previous 12 months: "
        f"{trend.get('historicalAverage')}; dated changes in total: {trend.get('datedChanges')}; earliest dated record: {trend.get('firstDated')}"
        f"\nRecords listed above: {stage.get('keyRecords')}; of these, kinds that usually come before a launch: {stage.get('preconditionRecords')}"
        f"\nSource types of the records below: {', '.join(sorted({str(record['sourceLabel']) for record in records}))}"
        f"\nPublic changes per year: {by_year}"
        f"\nTrends by source:\n{by_source}"
        + _coverage_facts(outlook)
    )
    return (
        f"You write the outlook section of a report on {company}, estimating its likely upcoming project from public records.\n\n"
        f"{signal}\n\nRecords:\n{lines}\n\nComputed facts (use these numbers exactly, do not change them):\n{facts}\n\n"
        "Answer with one JSON object and nothing else, with these keys:\n"
        f'"headline": one conclusive sentence starting with "{company}", naming the specific product, technology or service area and what the company is preparing (testing, launching, building, filing). No citation marks.\n'
        '"summary": two or three sentences with the key evidence, citing record numbers like [1] or [2][3]. Cite only records that '
        'support the headline; do not cite routine filings as evidence of a specific product.\n'
        '"likelihood": one sentence on how likely this is, giving the score as N/100.\n'
        '"trend": two sentences on the activity trend: the last 30 days against the usual month, and which sources are rising or falling (the last 6 months against the 6 before), using the counts above.\n'
        '"stage": one sentence on how far along this looks, giving both record counts above as digits (for example "1 of 4 records"). Records of a kind that usually comes '
        'before a launch point to an early, pre-launch stage; when none of them is that kind, do not call it advanced or close to launch.\n'
        '"watchFor": a list of two or three specific public records that would confirm it next.\n'
        '"caveat": one sentence noting this is an estimate from public records that the company has not announced.\n\n'
        "Rules: be conclusive and specific. Do not use vague words such as possible, activity, operations or various in the headline. "
        "Use only the facts above and do not invent product names or numbers. Do not mention people by name. Give no investment, "
        "legal or financial advice."
    )


def build_prompt(
    investigation: Mapping[str, Any],
    key_records: Sequence[Mapping[str, Any]],
    outlook: Mapping[str, Any],
) -> str:
    company = str(investigation["company"]["name"])
    interpretation = investigation.get("interpretation") or {}
    records = "\n".join(
        f"[{record['number']}] {record['sourceLabel']}, {_when(record, 'published ')}: {record['about']}"
        for record in key_records
    )
    likelihood = outlook.get("likelihood") or {}
    not_claimed = "; ".join(str(item) for item in outlook.get("notClaimed") or [])
    alternatives = "; ".join(str(item) for item in outlook.get("alternatives") or [])
    task = (
        f"Write a short, neutral outlook (three paragraphs, under 200 words) estimating what upcoming "
        f"project {company} may be preparing, based only on these public records."
        if outlook.get("hasSignal", True) else
        f"Write a short, neutral analysis (two or three paragraphs, under 200 words) of what {company}'s "
        "latest public records and longer trends suggest it may be preparing. No two independent sources "
        "changed within the same 30 days, so present it as a lower-confidence estimate."
    )
    return (
        f"{task}\n\n"
        f"Records:\n{records}\n\n"
        f"Estimated project: {(outlook.get('text') or {}).get('headline') or outlook.get('possibleProject')}\n"
        f"Estimated likelihood: {likelihood.get('meaning')}\n"
        f"Trends by source over the last 12 months: {_by_source_line(outlook)}\n"
        f"Activity trend: {(outlook.get('trend') or {}).get('direction')}, {(outlook.get('trend') or {}).get('summary')}\n"
        f"Stage: {(outlook.get('stage') or {}).get('summary')}\n"
        f"Rule-based explanation: {_text(interpretation.get('summary'))}\n"
        f"Other explanations: {alternatives}\n"
        f"Do not claim: {not_claimed}\n\n"
        "Rules: use only the facts above. Cite every sentence with the record numbers it relies "
        "on, like [1] or [2][3]. Separate paragraphs with a blank line. Call the project an "
        "estimate, never a confirmed plan. Give no investment, legal or financial advice. Do not "
        "mention people by name."
    )


def _coverage_facts(outlook: Mapping[str, Any]) -> str:
    rows = [row for row in outlook.get("coverage") or [] if row.get("found") == 0]
    if not rows:
        return ""
    return "\nSources that found nothing for this company (say so if it matters):\n" + "\n".join(f"- {row['source']}: {row['status']}" for row in rows)


def _by_source_line(outlook: Mapping[str, Any]) -> str:
    rows = (outlook.get("trend") or {}).get("bySource") or []
    return "; ".join(f"{row['source']} {row['recent']} in the last 6 months ({row['earlier']} in the 6 before)" for row in rows) or "none"


def _text(value: Any) -> str:
    """Join a string or list of strings (some investigations send a list)."""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "").strip()


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text[1:2].islower() else text


def _cited(text: str, marks: str) -> str:
    """Place citation marks before the sentence's final full stop."""
    return f"{text.strip().rstrip('.')} {marks}."


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def _when(record: Mapping[str, Any], prefix: str = "") -> str:
    if record.get("dated") is False:
        return f"collected {record['publishedAt'][:10]} (no publication date)"
    return f"{prefix}{record['publishedAt'][:10]}"
