"""Collect broad automotive public feeds for the configured company graph."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from packages.collectors.signalmap_collectors.automotive_live import (
    collect_automotive_universe,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=Path("signalmap.sqlite"))
    parser.add_argument("--model-year", type=int, default=None)
    parser.add_argument("--company", action="append", dest="companies")
    args = parser.parse_args()
    print(json.dumps(collect_automotive_universe(
        args.database, model_year=args.model_year, company_ids=args.companies
    ), indent=2))


if __name__ == "__main__":
    main()
