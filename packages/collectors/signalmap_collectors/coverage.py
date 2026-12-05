"""Coverage tiers for broad scans and reviewed deep investigations."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_coverage(path: str | Path = Path(__file__).parents[3] / "config/deep-coverage.json") -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))

def deep_companies(path: str | Path = Path(__file__).parents[3] / "config/deep-coverage.json") -> list[dict[str, Any]]:
    return list(load_coverage(path).get("companies", []))
