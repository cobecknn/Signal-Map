"""Evidence descriptions: one plain-English sentence per public record.

The language-model describer asks the local model to describe a few records
per call, using only each record's own fields. Any record it skips, or
describes badly, keeps the record's own text, so a report never depends on
the model being available. The original record text is always kept next to
the description.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from .llm import ModelUnavailableError

DESCRIPTION_LINE = re.compile(r"^\s*\[(\d+)\]\s*(.+?)\s*$")
MAX_DESCRIPTION_CHARS = 400


class EvidenceDescriber(Protocol):
    mode: str

    def describe(self, company: str, evidence: Sequence[Mapping[str, Any]]) -> dict[int, str]: ...


class RecordTextDescriber:
    """No model: each record is described by its own observed claim."""

    mode = "record text"

    def describe(self, company: str, evidence: Sequence[Mapping[str, Any]]) -> dict[int, str]:
        return {}


class LlmEvidenceDescriber:
    """Describe records with a language model, in small batches.

    ``limit`` caps how many records are described per report (key records
    first, then the newest), which keeps a report quick on a laptop GPU.
    """

    def __init__(self, complete: Callable[[str], str], *, batch_size: int = 6, limit: int = 40) -> None:
        self._complete = complete
        self._batch_size = batch_size
        self._limit = limit
        self.mode = "language model"

    def describe(self, company: str, evidence: Sequence[Mapping[str, Any]]) -> dict[int, str]:
        key = sorted((item for item in evidence if item.get("keyRecord")), key=lambda item: str(item.get("publishedAt")))
        rest = sorted((item for item in evidence if not item.get("keyRecord")), key=lambda item: str(item.get("publishedAt")), reverse=True)
        selected = [*key, *rest][: self._limit]
        descriptions: dict[int, str] = {}
        for start in range(0, len(selected), self._batch_size):
            batch = selected[start : start + self._batch_size]
            try:
                answer = self._complete(build_description_prompt(company, batch))
            except ModelUnavailableError:
                break
            except Exception:  # noqa: BLE001 - a failed batch keeps the record text
                answer = ""
            descriptions.update(parse_descriptions(answer, {int(item["number"]) for item in batch}))
        if selected and not descriptions:
            self.mode = "record text (language model unavailable)"
        else:
            self.mode = "language model"
        return descriptions


def build_description_prompt(company: str, records: Sequence[Mapping[str, Any]]) -> str:
    blocks = []
    for item in records:
        fields = [
            f"source: {item.get('sourceLabel')}",
            f"published: {str(item.get('publishedAt'))[:10]}" if item.get("dated", True) else "published: no publication date given",
            f"title: {item.get('title')}" if item.get("title") else "",
            f"record text: {item.get('about')}" if item.get("about") else "",
            f"technical label: {item.get('technicalLabel')}" if item.get("technicalLabel") else "",
            f"topics: {', '.join(item.get('topics') or [])}" if item.get("topics") else "",
            f"timing: {item.get('timing')}" if item.get("timing") else "",
        ]
        blocks.append(f"[{item['number']}]\n" + "\n".join(f"  {field}" for field in fields if field))
    return (
        f"Below are public records collected about {company}. For each record, write one plain-English "
        "sentence (at most 35 words) saying what the record is and what it shows about the company's "
        "activity. Use only that record's own fields. State what the record shows; do not say what it "
        "indicates, suggests or means for future plans (the analysis does that). Do not add facts, give "
        "advice or name people.\n\n"
        + "\n\n".join(blocks)
        + "\n\nAnswer with one line per record, in the form:\n[number] sentence"
    )


def parse_descriptions(answer: str, expected: set[int]) -> dict[int, str]:
    descriptions: dict[int, str] = {}
    for line in answer.splitlines():
        match = DESCRIPTION_LINE.match(line)
        if not match:
            continue
        number, text = int(match.group(1)), match.group(2).strip().strip('"')
        if number in expected and number not in descriptions and 0 < len(text) <= MAX_DESCRIPTION_CHARS and "http" not in text:
            descriptions[number] = text
    return descriptions
