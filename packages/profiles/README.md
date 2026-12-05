# profiles - slice 3 (Zhuotong)

This package stores company names, aliases, domains, and GitHub organisations. It also keeps a baseline so the system can tell whether a record is new for that company.

Shapes: `CompetitorProfile` → all slices · `NoveltyResult` → slice 4 (see `docs/contracts/`), stamped with `baselineVersion`.

## Implementation

- `ProfileStore` provides in-memory create, read, list, update and delete operations.
- Profiles can be exported to JSON and imported without losing contract fields.
- Profiles can be found by company name, alias, owned domain or current/previous GitHub organisation.
- `HostnameBaseline` stores known hostnames separately for each company profile.
- `check_novelty(...)` returns the agreed `NoveltyResult` contract without changing the baseline.
- `HostnameBaseline.promote(...)` adds a reviewed hostname and records a new baseline version.
- Contract dictionaries use the camelCase field names in `docs/contracts/interface-contracts.md`.

Novelty checks never update the baseline automatically. The baseline changes only after review, so an unverified observation cannot silently affect later results. See `docs/decisions/ADR-0002-baseline-drift.md`.

Persistence, API routes and pipeline integration are deferred until their shared inputs are confirmed.

## First profile

```python
from profiles import ProfileStore

store = ProfileStore()
store.create(
    "General Motors",
    aliases=["GM"],
    root_domains=["gm.com", "onstar.com"],
    github_orgs=["gm"],
)

saved = store.export_json()
restored = ProfileStore()
restored.import_json(saved)
```

## Run the tests

```bash
pytest packages/profiles -q
```
