from collections.abc import Callable

from .describe import EvidenceDescriber, LlmEvidenceDescriber, RecordTextDescriber
from .documents import to_docx, to_pdf
from .export import to_html, to_markdown
from .llm import complete_from_env
from .narrative import (
    LlmNarrativeWriter,
    NarrativeWriter,
    RuleNarrativeWriter,
)
from .outlook import evidence_trend, forecast
from .records import records_investigation
from .report import DISCLAIMER, REPORT_VERSION, build_report


def writers_from_env(
    complete: Callable[[str], str] | None = None,
) -> tuple[NarrativeWriter, EvidenceDescriber]:
    """The analysis writer and evidence describer, sharing one local model client.

    Without a model (``SIGNALMAP_LLM=off``) both use fixed rules. With one,
    each still falls back to rules whenever the model is unreachable.
    """
    complete = complete or complete_from_env()
    if complete is None:
        return RuleNarrativeWriter(), RecordTextDescriber()
    return LlmNarrativeWriter(complete), LlmEvidenceDescriber(complete)


def writer_from_env() -> NarrativeWriter:
    return writers_from_env()[0]


__all__ = [
    "DISCLAIMER",
    "REPORT_VERSION",
    "EvidenceDescriber",
    "LlmEvidenceDescriber",
    "LlmNarrativeWriter",
    "NarrativeWriter",
    "RecordTextDescriber",
    "RuleNarrativeWriter",
    "build_report",
    "complete_from_env",
    "evidence_trend",
    "forecast",
    "records_investigation",
    "to_docx",
    "to_html",
    "to_markdown",
    "to_pdf",
    "writer_from_env",
    "writers_from_env",
]
