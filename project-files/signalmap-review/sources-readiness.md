# Is SignalMap ready for different sources?

Checked on 3 October 2026 against the code in this repository.

**Short answer:** the report side (outlook, evidence list, Qwen descriptions and analysis, PDF and Word downloads) is ready for any source. Any record that arrives as a `PublicEvent` and whose source is in `config/sources/catalog.json` shows up correctly. The limit is on the collection side: the web app's **Run live collection** only runs a fixed set of seven source types, so a new source needs a few lines of wiring before it reaches the web app.

## What each source can do today

| Source | Adapter exists | Runs from the web app | Notes |
|---|---|---|---|
| FCC experimental licences | Yes | Yes | One feed for all companies, matched by applicant name |
| NHTSA vPIC models | Yes | Yes, for companies with NHTSA makes | No publication date: shown as one listing per collection |
| Certificate Transparency | Yes | Yes, per company domain | Routine renewals filtered out |
| Domain registration (RDAP) | Yes | Yes, per company domain | |
| US Federal Register | Yes | Yes, by company name | |
| SEC filings (registration, 8-K, proxy) | Yes | Only for 12 companies | Needs a CIK; hard-coded in `SEC_CIKS` in `packages/collectors/signalmap_collectors/automotive_live.py` |
| ClinicalTrials.gov | Yes | Only for industry "Pharmaceuticals" | |
| NSW planning, AusTender, ACCC acquisitions | Yes | **No** | Only run by `python -m scripts.collect_targets` (`collection_runner.py`) |
| UK Companies House | Yes | **No** | Needs a free Companies House API key; searches by company name; script only |
| The other 25 catalogued sources | No | No | Listed in the catalog for planning; no adapter yet |

## Checked in the report code

- **Labels:** the source name comes from the catalog, and an unknown source falls back to its id instead of failing (test: `test_any_source_produces_a_report_even_without_a_label_or_hint`).
- **What to watch for next:** the hint list covers all 12 implemented sources, with a generic hint for anything else.
- **Duplicate rows:** grouping uses only `sourceId`, record URL and dates (`packages/reporting/reporting/changes.py`), so it works the same for every source. Rows with no publication date are one listing per collection; dated rows from one response are one item.
- **Qwen:** descriptions and analysis are built from each record's own fields, with nothing specific to one source.

## Gaps for a brand-new company or source

1. **Live collection plan is fixed.** `collect_automotive_universe` in `automotive_live.py` lists the lanes by hand. To use a new adapter in the web app, add one line there (for example `lanes.append(MyAdapter(company.canonical_name, entity_ref=company.entity_ref, http=http))`).
2. **SEC needs a CIK.** Companies added through the search box get no SEC records unless their CIK is added to `SEC_CIKS`. A lookup from SEC's public `company_tickers.json` would remove this limit (slice 5).
3. **Noise filter covers certificates only.** Other high-volume sources pass every row as a possible signal (`noise.py`, slice 2).
4. **Explanations have fixed source pairs.** `interpretation.py` has specific wording for FCC + NHTSA + certificates and FCC + SEC; every other mix gets the general wording, which is correct but less specific.
5. **Company matching uses names, domains and NHTSA makes.** A source that names companies differently (for example by registration number) needs a matching rule in `company_graph.py`.

## Adding a new source, step by step

1. Add (or check) its entry in `config/sources/catalog.json`: id, name, family, `timeClass`, `independenceGroup`. Run `python -m pytest packages/collectors` to validate the catalog.
2. Write an adapter with `source_id`, `checkpoint_key`, `fetch(checkpoint)` returning a `SourceBatch`, and `parse(record, raw_hash=..., fetched_at=...)` returning a `PublicEvent`. Copy the shape of `FederalRegisterAdapter` in `adapters/public_records.py`. Set `official_published_at` to the source's own date when it has one, never the fetch time; leave it equal to `fetched_at` only when the source gives no date.
3. Add a fixture-based test in `packages/collectors/tests/` (tests never call live APIs).
4. Add one line to the lane list in `automotive_live.py` so the web app collects it.
5. Optionally add a "what to watch for" hint for it in `packages/reporting/reporting/outlook.py`.

No change to the report, the web pages or the PDF and Word downloads is needed.
