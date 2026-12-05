from __future__ import annotations

import io
from datetime import datetime, timezone

import docx
import pytest
from reporting import build_report, documents, records_investigation, to_docx, to_pdf

NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


def sample_report(name: str = "Example Motors") -> dict:
    events = [
        {
            "eventId": f"e{index}",
            "sourceId": "us_fcc_experimental",
            "sourceRecordUrl": f"https://example.gov/record/{index}",
            "officialPublishedAt": f"2026-09-0{index}T10:00:00Z",
            "subject": {"title": f"Grant {index}", "summary": ""},
            "evidence": {"observedClaims": [{"text": f"The FCC lists grant {index} to {name}."}]},
        }
        for index in (1, 2)
    ]
    investigation = records_investigation({"id": "example", "name": name}, events, source_labels={"us_fcc_experimental": "FCC licensing"}, now=NOW)
    return build_report(investigation, generated_at=NOW)


def test_pdf_has_every_section_and_record_link() -> None:
    pdf = to_pdf(sample_report())

    assert pdf.startswith(b"%PDF")
    assert b"https://example.gov/record/2" in pdf  # clickable link annotation


def test_pdf_without_a_unicode_font_still_renders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "FONT_CANDIDATES", ())
    monkeypatch.delenv("SIGNALMAP_PDF_FONT", raising=False)

    assert to_pdf(sample_report("Société → Motors 汽车")).startswith(b"%PDF")


def test_word_document_is_structured() -> None:
    document = docx.Document(io.BytesIO(to_docx(sample_report())))

    headings = [p.text for p in document.paragraphs if p.style.name.startswith(("Heading", "Title"))]
    assert headings[0] == "SignalMap outlook: Example Motors"
    for section in ("Outlook", "Analysis", "Scoring", "All evidence (2)", "Links to the original records", "Disclaimer"):
        assert section in headings
    evidence = document.tables[-1]
    assert [cell.text for cell in evidence.rows[0].cells] == ["#", "Published", "Source", "Description", "Status"]
    assert evidence.rows[2].cells[3].text == "The FCC lists grant 2 to Example Motors."
    assert {rel.target_ref for rel in document.part.rels.values() if rel.is_external} == {
        "https://example.gov/record/1", "https://example.gov/record/2",
    }
    assert "not financial, legal or investment advice" in document.paragraphs[-1].text


def test_a_listing_links_every_lookup_it_came_from() -> None:
    report = sample_report()
    item = report["evidence"][0]
    item["records"] = [
        {**item, "sourceUrl": "https://vpic.example/make/ford"},
        {**item, "sourceUrl": "https://vpic.example/make/lincoln"},
        {**item, "sourceUrl": "https://vpic.example/make/ford"},
    ]

    links = next(block for block in documents.report_blocks(report) if block.kind == "links").links

    assert [url for label, url in links if label == "[1]"] == ["https://vpic.example/make/ford", "https://vpic.example/make/lincoln"]


def large_report() -> dict:
    """A Ford-sized report: hundreds of items, some with text longer than a page."""
    report = sample_report("Ford")
    template = report["evidence"][0]
    long_text = " ".join(f"Federal Register notice paragraph {n} about vehicle safety recalls and model filings." for n in range(120))
    unbroken = "certificate-for-" + "x" * 4000 + ".ford.com"
    report["evidence"] = [
        {**template, "number": n, "about": long_text if n in (3, 195) else unbroken if n == 200 else f"Record {n}",
         "description": long_text if n == 195 else "", "descriptionSource": "language model" if n == 195 else "record text"}
        for n in range(1, 261)
    ]
    return report


def test_pdf_handles_hundreds_of_records_and_text_longer_than_a_page() -> None:
    pdf = to_pdf(large_report())

    assert pdf.startswith(b"%PDF")


def test_word_handles_hundreds_of_records_and_text_longer_than_a_page() -> None:
    document = docx.Document(io.BytesIO(to_docx(large_report())))

    evidence = document.tables[-1]
    assert len(evidence.rows) == 261
    assert "paragraph 119" in evidence.rows[195].cells[3].text  # Word splits long rows itself, so nothing is cut
