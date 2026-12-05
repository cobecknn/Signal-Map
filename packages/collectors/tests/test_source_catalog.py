from __future__ import annotations

import json
from pathlib import Path

import jsonschema

from packages.collectors.signalmap_collectors.catalog import (
    catalog_markdown,
    require_valid_catalog,
    validate_catalog,
)

ROOT = Path(__file__).parents[3]
CATALOG_PATH = ROOT / "config" / "sources" / "catalog.json"
SCHEMA_PATH = ROOT / "schemas" / "source-catalog.schema.json"


def test_catalog_matches_json_schema() -> None:
    catalog = json.loads(CATALOG_PATH.read_text())
    schema = json.loads(SCHEMA_PATH.read_text())

    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(catalog)


def test_catalog_passes_signalmap_evidence_rules() -> None:
    catalog = require_valid_catalog(CATALOG_PATH)

    assert validate_catalog(catalog) == []
    assert len({source["family"] for source in catalog["sources"]}) >= 30
    assert all(source["absenceMeaning"] for source in catalog["sources"])


def test_catalog_keeps_late_and_confidential_sources_out_of_early_use() -> None:
    sources = {
        source["id"]: source
        for source in require_valid_catalog(CATALOG_PATH)["sources"]
    }

    assert sources["us_hsr_confidential"]["status"] == "rejected"
    assert sources["us_sec_form_d"]["preactivityEligible"] is False
    assert sources["us_sec_form_8k"]["preactivityEligible"] is False
    assert sources["global_voluntary_company_activity"]["tier"] == "D"


def test_readable_source_list_is_up_to_date() -> None:
    expected = catalog_markdown(require_valid_catalog(CATALOG_PATH))
    actual = (ROOT / "docs" / "research" / "public-source-list.md").read_text()

    assert actual == expected
