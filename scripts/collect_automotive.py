"""Collect the real General Motors automotive source set into the evidence store."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from packages.collectors.signalmap_collectors.automotive_live import (
    collect_general_motors,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=Path("signalmap.sqlite"))
    arguments = parser.parse_args()
    print(json.dumps(collect_general_motors(arguments.database), indent=2))


if __name__ == "__main__":
    main()
