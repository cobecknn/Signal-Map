"""Run free live collectors for the monitored company file."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from packages.collectors.signalmap_collectors.collection_runner import (
    collect_broad_sources,
    collect_target,
)
from packages.collectors.signalmap_collectors.policy import CollectionPolicy
from packages.collectors.signalmap_collectors.store import EvidenceStore
from packages.collectors.signalmap_collectors.targets import load_targets

ROOT = Path(__file__).parents[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--database", type=Path, default=Path("signalmap.sqlite"))
    arguments = parser.parse_args()
    policy = CollectionPolicy.load(ROOT / "config" / "collection-policy.json")
    arguments.database.parent.mkdir(parents=True, exist_ok=True)
    output = []
    with EvidenceStore(
        arguments.database,
        max_record_bytes=policy.max_record_bytes,
        max_total_bytes=policy.max_total_bytes,
    ) as store:
        output.append(collect_broad_sources(store))
        for target in load_targets(arguments.targets):
            output.append(collect_target(target, store, environment=os.environ))
    print(json.dumps(output, indent=2))
