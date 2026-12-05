# SignalMap

**See what a company may be preparing, before it announces it, from public records alone.**

SignalMap collects public filings, approvals and certificate records about a company, filters out routine noise, compares what is left with that company's own history, and writes a cited outlook report. The plain-English descriptions and the outlook analysis are written by a **local language model (Qwen, through Ollama) running on your own GPU**: no hosted AI service, no API key, and nothing leaves your machine.

> UTS 41129 Software Innovation Studio · Spring 2026 · Group 28
> This repository holds the latest local-LLM build of SignalMap (v18) plus the project's supporting files (pitch, docs, reviews, A2 evidence).

![SignalMap company page](project-files/signalmap-review/company-page-preview.png)

## Contents

- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Project files](#project-files)
- [Data ethics](#data-ethics)
- [Team](#team)
- [Original README](#original-readme)

## What it does

1. **Analyse any company.** Type a company name (and optionally its website) on the home page. SignalMap adds it and starts collecting its public records.
2. **Read the outlook.** The company page shows a possible upcoming project, its likelihood, the activity trend, an analysis with numbered citations, and every collected record.
3. **Check every claim.** Each record has a one-sentence description, its original fields, first-seen time, raw-content hash and a link back to the source.
4. **Export the report.** Open the outlook report as a web page, or download it as **PDF** or **Word** (outlook, analysis, scoring, activity over time, all evidence with links, and the disclaimer).

If Ollama is not running, everything still works and SignalMap falls back to fixed-rule text.

| Home | Outlook report |
|---|---|
| ![Home](project-files/signalmap-review/home-preview.png) | ![Report](project-files/signalmap-review/report-preview.png) |

## Quick start

You need **Python 3.12**, **Node.js 22.6+**, **Git** and, for the local model, **[Ollama](https://ollama.com/download)**. Windows users should follow the step-by-step **[SETUP.md](SETUP.md)**.

```bash
# 1. Install dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
npm ci

# 2. (Optional) download the local model and check SignalMap can reach it
ollama pull qwen2.5:14b-instruct-q6_K      # 12 GB, about 13-14 GB VRAM
.venv/bin/python -m scripts.check_llm

# 3. Start the web app (port 3000) and the API (port 8010) together
npm run dev
```

Open <http://127.0.0.1:3000>. Ctrl+C stops both services.

On Windows PowerShell use `.\.venv\Scripts\python.exe` instead of `.venv/bin/python` and `npm.cmd` instead of `npm`.

**Smaller GPU?** Set `SIGNALMAP_LLM_MODEL` to a smaller Qwen, for example `qwen2.5:7b` for an 8 GB card. SETUP.md has a table of models for every VRAM size.

**Offline demo:** set `SIGNALMAP_SNAPSHOT_MODE=true` before `npm run dev` to use the cached General Motors snapshot (real public records fetched on 26 Aug 2026).

### Main settings

| Variable | Default | Purpose |
|---|---|---|
| `SIGNALMAP_LLM` | on | `off` uses fixed-rule text only |
| `SIGNALMAP_LLM_MODEL` | `qwen2.5:14b-instruct-q6_K` | Ollama model name |
| `SIGNALMAP_LLM_BASE_URL` | `http://localhost:11434/v1` | Any OpenAI-compatible local server (llama.cpp, LM Studio) |
| `SIGNALMAP_SNAPSHOT_MODE` | `false` | `true` serves the cached snapshot |
| `SIGNALMAP_API_PORT` | `8010` | Change if the port is taken |
| `SIGNALMAP_AUTO_COLLECT` | `true` | `false` stops automatic first-run collection |

The full list and troubleshooting are in [SETUP.md](SETUP.md#settings).

## How it works

```text
COLLECT          →  FILTER NOISE     →  CHECK NOVELTY       →  CORRELATE & SCORE     →  REPORT
FCC, NHTSA, CT,     strip repeats,      new compared with      independent sources,     cited outlook,
RDAP, SEC, Fed.     renewals and        this company's own     time windows,            written by local
Register, trials    routine changes     history?               source diversity         Qwen (or rules)
```

- **Next.js** web app in `apps/web`, **FastAPI** backend in `apps/api`, and the evidence pipeline as testable Python packages in `packages/`.
- Every record is stored raw and as a versioned, normalised `PublicEvent` in a local **SQLite** evidence store.
- Repeated records from one source never count as independent corroboration.
- Observed facts, correlated analysis and inferred meaning are kept visually separate in the UI.
- The local-LLM client is in `packages/reporting/reporting/llm.py`; it talks to any OpenAI-compatible endpoint and caches answers while the API runs.

### Checks

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
npm run typecheck && npm run lint:web && npm run build
```

Tests use a fake model and fixtures, so they never call Ollama or a public API.

## Repository layout

```text
.
├── apps/
│   ├── api/                 FastAPI backend (collection, scoring, reports)
│   └── web/                 Next.js web app (search, company page, report, timeline)
├── packages/
│   ├── collectors/          public-record collectors (FCC, NHTSA, CT, RDAP, SEC, ...)
│   ├── noise-filter/        routine-activity filter
│   ├── profiles/            company profiles and novelty baseline
│   ├── relevance/           relevance scoring
│   └── reporting/           outlook reports, PDF/Word export, local LLM client
├── config/                  company universe, collection policy, sources
├── scripts/                 collectors and the check_llm helper
├── openclaw-skills/         read-only analyst skill package
├── docs/                    ADRs, contracts, compliance, research, security
├── tests/                   fixtures and integration tests
├── SETUP.md                 Windows + local Qwen setup guide
└── project-files/           pitch, docs, reviews, A2 evidence and archives (see below)
```

## Project files

Everything else from the project lives in [`project-files/`](project-files):

| Folder | What is in it |
|---|---|
| [`signalmap-docs/`](project-files/signalmap-docs) | Local-LLM explainer and LLM code walkthrough (PDF) |
| [`signalmap-pitch/`](project-files/signalmap-pitch) | Solution slides (PPTX and PDF) and outstanding-work notes |
| [`signalmap-voiceover/`](project-files/signalmap-voiceover) | Demo voiceover script |
| [`signalmap-review/`](project-files/signalmap-review) | Slice 6 code reviews, patches v2 to v18, status reports, sample reports, previews and the `signalmap-v18.zip` archive |
| [`signalmap-peer-review/`](project-files/signalmap-peer-review) | Peer feedback |
| [`a2-evidence/`](project-files/a2-evidence) | A2 design-thinking drafts, final document, AI-use appendix and evidence pack |
| [`uploads/`](project-files/uploads) | Original uploaded reference files (handbook, pitch template, screenshots, drafts) |
| `signalmap-main.zip`, `1-10-2026.zip` | Earlier snapshots of the team repository and its slice branches (Sep and 1 Oct 2026) |
| `Screenshot *.png` | App screenshots from early October |

## Data ethics

SignalMap reads public records only. It never scans or probes a company's systems, never bypasses authentication or paywalls, never scrapes LinkedIn or tracks individuals, and never gives investment advice. Every conclusion is traceable to a captured public record, and the absence of a record is never treated as proof. Every report carries a disclaimer.

## Team

| # | Slice | Owner |
|---|-------|-------|
| 1 | CT collection & normalisation | Abir |
| 2 | Noise filter | Ahmed |
| 3 | Competitor profile & novelty | Zhuotong |
| 4 | Relevance scoring & topic matching | Andrew |
| 5 | Broad public records and supporting sources | Ibrahim |
| 6 | Report generation, local LLM & timeline UI | Phoenix |
| 7 | Infra, CI/CD, scheduling, testing, compliance | Ben |

Team repository: [mosey11/signalmap](https://github.com/mosey11/signalmap)

---

## Original README

The team's original README, kept unchanged below (headings moved down two levels).

### SignalMap

[![CI](https://github.com/mosey11/signalmap/actions/workflows/ci.yml/badge.svg)](https://github.com/mosey11/signalmap/actions/workflows/ci.yml)

A tool that uses public records to show what a company may be preparing before it announces it.

> 41129 Software Innovation Studio · Spring 2026 · UTS · Group 28

#### The thesis

Companies do not go from an idea to an announcement in one step. Some activities require a public record first, such as a company registration, planning application, government buying notice, acquisition review or public certificate. SignalMap starts with those records. GitHub, job ads and domain records can support them, but cannot prove a plan by themselves.

#### The four-stage pipeline

```
COLLECT        →  FILTER NOISE   →  CHECK NOVELTY  →  SCORE RELEVANCE →  REPORT
public filings,   strip repeats,    is this new to     does it relate     timeline +
approvals, CT,     renewals and      this company's     to the user's      evidence-cited
GitHub/jobs/RDAP   routine changes   known baseline?    chosen topic?      narrative
```

The filter is important because raw certificate data contains too much routine activity.

#### Repository structure

```
signalmap/
├── docs/
│   ├── decisions/        # ADRs - one file per decision, numbered
│   ├── contracts/        # interface contracts (freeze Fri 21 Aug)
│   ├── research/         # market research, interview notes
│   ├── compliance/       # per-source: what, why public, terms, rate limit
│   └── security/         # threat notes, secrets handling
├── apps/
│   ├── web/              # slice 6 - Phoenix
│   └── api/              # backend routes
├── packages/
│   ├── collectors/       # slice 1 - Abir · slice 5 - Ibrahim
│   ├── noise-filter/     # slice 2 - Ahmed
│   ├── profiles/         # slice 3 - Zhuotong
│   ├── relevance/        # slice 4 - Andrew
│   └── reporting/        # slice 6 - Phoenix
├── tests/
│   ├── fixtures/         # cached real API responses - never hit live APIs in CI
│   └── integration/
└── .github/workflows/ci.yml   # slice 7 - Ben
```

#### Team slices

| # | Slice | Owner |
|---|-------|-------|
| 1 | CT collection & normalisation | Abir |
| 2 | Noise filter (stage 1) | Ahmed |
| 3 | Competitor profile & novelty (stages 0 + 2) | Zhuotong |
| 4 | Relevance scoring & topic matching (stage 3) | Andrew |
| 5 | Broad public records and supporting sources | Ibrahim |
| 6 | Report generation & timeline UI | Phoenix |
| 7 | Infra, CI/CD, scheduling, testing, compliance | Ben |

Andrew reviews and pairs; he does not implement other people's slices.

#### Working rules

- Branch naming: `slice-N/short-description`
- `main` is protected: one approving review plus green CI
- Commit from your own account, from your own machine, always
- Conventional commit prefixes: `feat:` `fix:` `test:` `docs:` `refactor:`
- Build collectors against cached fixtures in `tests/fixtures/`, not live APIs
- A task is done when its tests pass, another person reviews it, the board is updated, and the team can demo it.

#### Hard rules

1. No active scanning. SignalMap reads public records and never probes a company system.
2. No LinkedIn scraping. Use public company careers pages.
3. No credentials, no authentication bypass, no paywalled sources. Ever
4. Never report or exploit a security weakness.
5. Companies only, never individuals
6. Every claim cites its raw record
7. Explicit non-advice framing, disclaimer on every generated report

#### Key dates

| Date | What |
|------|------|
| Thu 20 Aug 23:59 | A1 pitch slides uploaded |
| Fri 21 Aug | A1 pitch presented · interface contracts agreed |
| Fri 4 Sep | Milestone: full path demoed live from deployed URL |
| Thu 8 Oct | Feature freeze |
| Thu 22 Oct 23:59 | A4 final slides + demo video · A5 final slides |
| Fri 23 Oct | Live demo + exhibition |
| Thu 5 Nov 23:59 | A2 design thinking document + A3-2 peer review |

Every member commits to `main` at least once per week. Journals due 23:59 Thursday in the Group 28 OneNote.

#### Run locally

SignalMap uses the stack selected in [ADR-0001](docs/decisions/ADR-0001-core-stack.md): a Next.js web application and FastAPI backend, with the evidence pipeline kept in testable Python modules.

Use Python 3.12 and Node.js 22.6 or later. Windows users with a local GPU can follow the step-by-step [SETUP.md](SETUP.md). First-time setup on macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
npm ci
```

On Windows, run these commands in PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
npm.cmd ci
```

If Python is not installed, `uv venv --python 3.12 .venv` can install it and create the environment. Then use `uv pip install --python .venv\Scripts\python.exe -r requirements.txt -r requirements-dev.txt`.

Start both services with the Shadowbroker-style unified launcher:

```bash
npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). The launcher starts the web application on port 3000 and the API on port 8010, and stops both together with Ctrl+C. On Windows, use `npm.cmd run dev`; the launcher selects `.venv\Scripts\python.exe` automatically.

If port 8010 is already occupied, use `SIGNALMAP_API_PORT=8011 npm run dev` on macOS/Linux, or `$env:SIGNALMAP_API_PORT = "8011"; npm.cmd run dev` in PowerShell. The launcher passes the matching backend address to Next.js automatically.

Live mode is the default. On first startup, an empty SQLite store automatically collects public records in the background. The investigation queue shows progress and updates as records arrive. Use **Run live collection** on the queue to retry or refresh all configured companies, or on a company investigation to refresh that company. Collection can take several minutes; unavailable sources are reported and successful records are kept. Set `SIGNALMAP_AUTO_COLLECT=false` to disable automatic first-run collection. For an immediate walkthrough without network collection, enable the explicitly labelled snapshot below.

##### Local language model (Ollama + Qwen)

Each record's plain-English description and the outlook analysis are written by Qwen running on your own GPU through [Ollama](https://ollama.com/download). No hosted AI service or API key is used. Install Ollama, then:

```powershell
ollama pull qwen2.5:14b-instruct-q6_K   # 12 GB download, about 13-14 GB VRAM while running
.\.venv\Scripts\python.exe -m scripts.check_llm
```

SignalMap uses `http://localhost:11434/v1` and that model by default; set `SIGNALMAP_LLM_MODEL` for another size (`qwen2.5:14b` for about 10 GB of VRAM, `qwen2.5:7b` for an 8 GB GPU) or `SIGNALMAP_LLM=off` for fixed-rule text only. If Ollama is not running, reports fall back to fixed-rule text automatically. The full walkthrough, a table of Qwen models for each GPU memory size, settings and troubleshooting are in [SETUP.md](SETUP.md) (see [Changing the Qwen model](SETUP.md#changing-the-qwen-model)).

To run them separately:

```bash
SIGNALMAP_SNAPSHOT_MODE=true .venv/bin/python -m uvicorn apps.api.main:app --reload --port 8010
npm run dev:web
```

#### Presentation snapshot and live collection

The optional instant presentation path is a cached snapshot of genuine public responses fetched on 26 August 2026—not fictional data and not described as live. The explicit presentation command on macOS/Linux is:

```bash
SIGNALMAP_SNAPSHOT_MODE=true npm run dev
```

In PowerShell:

```powershell
$env:SIGNALMAP_SNAPSHOT_MODE = "true"
npm.cmd run dev
```

Set `$env:SIGNALMAP_SNAPSHOT_MODE = "false"` before restarting to return to live mode. There is no need to activate the Python environment when using the unified launcher.

The UI labels this path `Cached public snapshot`, includes the collection timestamp and exact source endpoints, and requires no API keys. Set `SIGNALMAP_SNAPSHOT_MODE=false` to disable `/snapshot/*` (legacy `/demo/*` aliases are also disabled).

Run a genuine network collection into the same versioned evidence store with:

```bash
.venv/bin/python -m scripts.collect_automotive --database signalmap.sqlite
```

Run the feed-first automotive universe collector with:

```bash
.venv/bin/python -m scripts.collect_automotive_universe --database signalmap.sqlite
```

That fetches the FCC feed once, then schedules NHTSA, Certificate Transparency, domain-registration RDAP, Federal Register, SEC filings (including 8-K current reports), and applicable clinical-trial lanes for the configured graph entities. It checks every configured domain and vehicle make. The default NHTSA model year is the current year plus one; use `--model-year` to override it. CT issuance and RDAP registration are intentionally separate evidence families for website activity. Use it for discovery; use the smaller General Motors command when you only need a fast detail refresh. The default graph contains 20 canonical automotive groups and NHTSA currently contributes 12,348 manufacturer names; unresolved names remain unresolved until a reviewed alias/domain link is added.

The queue and investigations use the same collection plan as the command-line collectors. `POST /collection` starts a background collection (`?company_id=general-motors` limits its scope); `GET /collection` reports progress and source results. Repeated requests reuse the running job within the local API process. Run one API worker per local database. Snapshot mode never starts collection automatically.

##### 30–60 second walkthrough

1. Open `/` and select the General Motors signal marked **Possible upcoming activity**.
2. Point to the evidence-layers rail: 498 public records checked across FCC, NHTSA and certificate logs, with collection freshness visible.
3. On the company investigation, point to the low retained history and the three-record current 30-day window.
4. Follow the three observed records: an FCC experimental grant, an OnStar/GM certificate issuance and NHTSA vehicle information.
5. Select one. Show its captured public fields, first-seen time, rule trail, raw-content hash and original record/API URL.
6. Close the drawer and show why the records were grouped: one resolved company, 30 days, three independent public systems, shared vehicle-technology context and collapsed same-source repeats.
7. Show **Possible vehicle-technology and product-readiness activity**, then point to **Inference — not a confirmed company announcement**.
8. Finish with **498 checked → 495 routine/out of scope → 3 retained**. If the network is suitable, use **Run live collection** to save fresh raw records to SQLite.

#### Architecture

```text
global feeds → normalise → resolve company graph → filter noise → compare with each company history → rank anomalies → correlate → interpret → present evidence
```

- `PublicEvent` is the normalised evidence contract. It retains original source fields, timestamps, record URL, raw-content hash, parser version, entity link, and observed claims.
- The evidence store keeps raw records and versioned normalised events in SQLite. Existing scheduled collectors and supporting GitHub/jobs/RDAP work remain available.
- Live FCC, NHTSA and Certificate Transparency adapters enter through the same `SourceRecord → PublicEvent` pipeline and persist raw payloads, hashes, checkpoints, run health and versioned normalised events.
- Discovery is feed-first where possible: the FCC feed is fetched once and resolved by applicant, certificate records are resolved by root domain, and the NHTSA make registry seeds a 12,348-name universe. The canonical automotive graph currently contains 20 parent/brand groups and can be expanded without changing the event contract.
- `discovery.py` ranks companies from recent volume versus their own baseline, independent source diversity and time-bounded clusters. It does not require a topic chosen in advance.
- `interpretation.py` creates cautious explanations from the selected records using fixed rules.
- The presentation snapshot is a curated cache of records returned by those public endpoints. Filter counts, history, correlation reasons and collection metadata are produced in the backend rather than duplicated in React components.
- Correlation requires different independence groups. Repeated records from one source cannot count as independent corroboration.
- The frontend consumes FastAPI responses and keeps observed facts visually separate from correlated analysis and inferred meaning.
- A runtime `/api/*` proxy and unified dual-server launcher adapt the proven local/deployed service pattern from Shadowbroker without importing its geospatial or security-console interface.

The public snapshot is in `tests/fixtures/automotive/general_motors_public_snapshot.json`; its projection is in `packages/collectors/signalmap_collectors/automotive_demo.py`, and live orchestration is in `packages/collectors/signalmap_collectors/automotive_live.py`. The read-only OpenClaw-compatible analyst package is in `openclaw-skills/signalmap/`; it can query evidence but cannot create or alter findings.

#### Verification

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
npm run typecheck
npm run lint:web
npm run build
```

Tests never call public APIs. Automotive coverage checks all three live parsers with injected responses, provenance, snapshot-derived filter totals, company-specific history, API routing and the rule that same-source duplicates do not become independent evidence.

#### Data ethics

SignalMap keeps the original project boundaries:

- public records only;
- no authentication bypass, active scanning, or vulnerability probing;
- no LinkedIn scraping or tracking named individuals;
- no inference about private repositories;
- no unsupported facts in the evidence set;
- no investment advice or stock-market predictions;
- every conclusion traceable to a captured public record;
- absence of a record is not treated as proof.

#### Reproducing findings on another machine

Git distributes the collector code, company configuration and analysis rules. It does not distribute `signalmap.sqlite`. A fresh checkout builds its own evidence store from public responses when the live API starts. No copy of a developer's database or manually generated report is required.

Rankings, history charts, filtering counts, correlations and explanations are derived on request from the records in that store. The same records and observation timestamps produce the same analysis, including deterministic choices when several records share a date. Refreshing collection makes newly saved evidence available to those calculations immediately.

Independent live collections are not guaranteed to contain identical records: feeds change, sources can be unavailable, and older records may no longer be retrievable. Collection timestamps and first-seen history belong to each machine; a new installation does not inherit 90 days of observation history. Exact historical parity would require a shared evidence store or an explicit export/import of the same observations. The labelled snapshot is the existing repeatable offline walkthrough.

#### Cached versus live data

The polished General Motors investigation uses real records cached from three public endpoints. The cache makes the presentation instant and repeatable; the UI never calls it live. The inference and retention decisions are SignalMap analysis and remain explicitly separate from observed source facts.

The discovery surface is not a manually curated GM feed: `/snapshot/discoveries` and `/discoveries` rank the companies represented in the graph from event volume, company-specific history, source diversity and temporal clustering. The snapshot intentionally contains one reviewed candidate; a live universe collection populates the same ranking contract across the graph.

The live automotive collector has been exercised end to end: one FCC record, 25 deduplicated NHTSA model records and 100 Certificate Transparency issuances were saved in a fresh SQLite evidence store, with zero failed source runs. Existing broad public-source collectors and supporting GitHub/jobs/RDAP work remain preserved.
