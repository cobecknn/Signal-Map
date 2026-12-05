# Update: 1 Oct snapshot (`1-10-2026.zip`)

The newer zip has six branch zips: main, slices 1, 2, 3, plus two new ones, `slice-5-windows-and-release-fixes` and `slice-7-deploy-and-reliability`. There is no slice 6 branch at all.

**What changed on main since the first zip**
- `requirements.txt` is fixed (fastapi, uvicorn, requests, tzdata).
- CI now installs requirements, runs all pytest plus ruff, and has a web job (npm ci, web tests, lint, build).
- The noise filter is merged (`packages/noise-filter`, plus `collectors/noise.py`), and the drawer says when a record was excluded.
- Web: new `LiveCollection` component and background collection jobs (`apps/api/collection_jobs.py`, `/collection`), the history chart scales properly and has an empty state, the home page empty message is clearer, and there is a first web test (`lib/collection.test.mjs`, run by `npm --workspace apps/web test`).
- Still unchanged: `packages/reporting` is README only, relevance is still the `0.1.0-stub` scorer and not called anywhere, the web app still never calls `/timelines` (so no clustered view), and nothing produces a narrative, citations list or export.

**Teammate branches touching your area (not merged yet)**
- Slice 5 adds a `/records` page that lists every saved public record with source filters and paging. It overlaps "drill-down to raw record", so don't build a separate one.
- Slice 7 adds a Dockerfile, fly.toml, ADR-0003 on API deployment and a collector-monitor workflow. No UI or reporting changes.

**Net effect for slice 6:** the demo minimum is still covered by teammates' UI. Your clear gap is unchanged: `packages/reporting` (report object with narrative, numbered citations and disclaimer, narrative interface with a stub in tests, export) and a clustered timeline view. Since CI now builds the web app and runs web tests, anything you add must pass `pytest`, `ruff`, `npm run lint:web`, `npm run build` and the web tests.

---

# Original review (first zip, `signalmap-main.zip`)

Source: `signalmap-main.zip`, read on Thu 1 Oct 2026. Read only; no code changed. Tests were not run (no Python deps installed in this sandbox).

## What is in the zip
- `signalmap-main/` is the main branch (GitHub: mosey11/signalmap). Everything below refers to it.
- `signalmap-slice-1-ct-collection/`, `-slice-2-noise-filter-v1/`, `-slice-3-profile-novelty/` are copies of teammates' branches.
- `signalmap-slice-6-outcome-generation(github_upload_test)/` is an empty git repo (0 commits, every file untracked). Its only differences from main are slice 3 profile export/import code and a working `requirements.txt`. It holds no reporting or UI work.
- `Document/` holds the Master Reference and pitch template PDFs.

## How the project is built now
The team moved away from the original five-stage contract chain. The working product is an automotive public-records investigator:
- **Python pipeline** in `packages/collectors/signalmap_collectors/`: FCC, NHTSA, Certificate Transparency, RDAP and Federal Register collectors write raw records and a normalised `PublicEvent` into SQLite (`store.py`), then `discovery.py` ranks companies, `evidence_correlation.py` groups records from independent sources, `interpretation.py` writes a rule-based explanation, and `investigation.py` / `automotive_demo.py` assemble the page data.
- **FastAPI** in `apps/api/main.py`: `/discoveries`, `/companies`, `/companies/{id}/investigation`, `/signal-sources`, refresh endpoints, and `/timelines/{entity_ref}`. Snapshot mode serves a cached real GM dataset (26 Aug).
- **Next.js web app** in `apps/web/` (Next 16, React 19, no tests).
- `packages/relevance` (Andrew) is a stub returning a fixed 0.5 score and is not called anywhere. `packages/profiles` (Zhuotong) exists but is not wired in. `packages/noise-filter` code exists only in the slice 2 copy, not on main.

## Slice 6 against the demo minimum
| Demo item | Status | Where |
|---|---|---|
| Timeline | Built | `InvestigationView.tsx`, "What changed, and when" section; key records or all records |
| Signal card | Built | home queue rows in `app/page.tsx`; timeline cards in `InvestigationView.tsx` |
| Drill-down to raw record | Built | `EvidenceDrawer`: captured fields, record ID, retention reasons, link to original record, raw JSON |
| Disclaimer | Built on the investigation page | footer from `investigation.py:112` / `automotive_demo.py:207` |

So the demo minimum already exists in the UI, written by a teammate. None of it is in Phoenix's name, and there is no git history in the zip showing who wrote it.

## Rest of the slice 6 list
| Item | Status |
|---|---|
| Real pipeline data | Done (live evidence store by default, snapshot as fallback) |
| Loading and error states | Done (`app/loading.tsx`, `app/error.tsx`) |
| Empty state | Only on the home queue; none on the investigation page |
| Signal-strength visual | Done ("How strong is this?" bars) |
| Clustered timeline view | Missing in UI. `collectors/timeline.py` builds clusters and `/timelines/{entity_ref}` serves them, but the web app never calls it |
| `packages/reporting` | README only, no code |
| `CompanyTimeline` contract output (narrative, citations, disclaimer) | Missing. Closest thing is `build_timeline()` in collectors |
| LLM narrative with inline citations, behind an interface | Missing. Explanations are fixed rules in `interpretation.py` |
| Report export | Missing |
| Web tests | None |
| Commit from Phoenix's account | None |

## Problems spotted
- `requirements.txt` on main is one line of prose ("Now I need to take over or by pass the scoring as well, update the pathway please") instead of `fastapi` and `uvicorn`, so the README setup fails. The slice 6 copy has the correct two lines.
- CI (`.github/workflows/ci.yml`) only runs `pytest packages` with pytest and jsonschema installed; it does not test `apps/api`, lint, or build the web app.

## What Phoenix could own before Thu 8 Oct
Since the UI already covers the demo, the gap that is clearly Phoenix's is `packages/reporting`:
1. A report builder that turns an investigation's events and clusters into the `CompanyTimeline` shape, with numbered citations to each source record and the disclaimer always attached.
2. A `NarrativeWriter` interface with a rule-based default (wrapping today's interpretation) and an optional LLM implementation, stubbed in tests.
3. A "Download report" button on the investigation page (Markdown or print-ready HTML), plus a clustered view using the existing `/timelines` data.
4. Tests for all of it, committed from Phoenix's own account.
