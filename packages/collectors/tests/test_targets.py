import json
from pathlib import Path

import jsonschema
import pytest

from packages.collectors.signalmap_collectors.targets import load_targets

ROOT = Path(__file__).parents[3]


def test_example_targets_match_schema_and_load() -> None:
    data = json.loads((ROOT / "config" / "targets.example.json").read_text())
    schema = json.loads((ROOT / "schemas" / "targets.schema.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(data)

    targets = load_targets(ROOT / "config" / "targets.example.json")

    assert targets[0].entity_ref == "au-acn:123456789"
    assert targets[0].rdap_domains == ("example.com",)


def test_targets_reject_urls_in_domain_fields(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "companies": [
                    {
                        "profileId": "bad",
                        "legalName": "Bad Example",
                        "entityRef": "company:bad",
                        "domains": ["https://example.com"],
                    }
                ]
            }
        )
    )

    with pytest.raises(ValueError, match="invalid domain"):
        load_targets(path)
