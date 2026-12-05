"""Update the readable source table from the checked JSON catalog."""

from pathlib import Path

from packages.collectors.signalmap_collectors.catalog import (
    catalog_markdown,
    require_valid_catalog,
)

ROOT = Path(__file__).parents[1]
CATALOG = ROOT / "config" / "sources" / "catalog.json"
OUTPUT = ROOT / "docs" / "research" / "public-source-list.md"


if __name__ == "__main__":
    OUTPUT.write_text(
        catalog_markdown(require_valid_catalog(CATALOG)), encoding="utf-8"
    )
