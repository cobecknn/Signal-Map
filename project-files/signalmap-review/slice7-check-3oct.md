# Slice 7 (deploy-and-reliability) check, 3 Oct 2026

Branch zip checked: signalmap-slice-7-deploy-and-reliability (Ben, PR #4). It is the 1 Oct main plus slice 7 changes, the same base our v18 uses.

## What slice 7 adds
- Dockerfile + fly.toml + ADR-0003: runs the API in a container on Fly.io (or Railway), SQLite on a volume at /data, port 8080, snapshot mode on by default.
- /health now really reads the database and returns 503 if it can't; new /health/collectors says when each source last succeeded and which are stale (over 24 h).
- Collector monitor GitHub workflow: every 3 hours it calls /health/collectors on the deployed API (does nothing until the repo variable SIGNALMAP_API_URL is set).
- HTTP client: retries timeouts and dropped connections (not only 429/5xx), jittered backoff, and a per-host circuit breaker (5 failures in a row = skip that host for 5 min).
- store.last_successful_runs(), an end-to-end integration test, HTTP client tests.
- No web (apps/web) changes.

## Does slice 7 work on its own
- pytest: 158 passed, 1 skipped. ruff: clean.
- Web tests 3/3, lint clean, build OK.
- BUG: the container it builds is broken in its default (snapshot) mode. The Dockerfile copies only apps/api, packages, config, schemas, and .dockerignore excludes tests/, but the snapshot data lives in tests/fixtures/automotive/general_motors_public_snapshot.json. Result: /companies, /snapshot/overview and /companies/{id}/investigation return 500 (FileNotFoundError). /health still says ok, so Fly's health check would not catch it. Reproduced by running uvicorn on exactly the files the Dockerfile copies. Fix for Ben: add `COPY tests/fixtures/automotive ./tests/fixtures/automotive` to the Dockerfile and `!tests/fixtures/automotive` after `tests` in .dockerignore (or move the fixture under packages/).

## Merging our v18 on top
- Git 3-way merge (main -> slice 7, main -> v18): one conflict, only in apps/api/main.py. Both sides added new code in the same places (our POST /companies and quiet_company_cards, their /health changes and two helpers). Fix = keep both sides, and use one import line:
  `from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response`
  The resolved file is in slice7-merge/main.py (v18 + slice 7, nothing else changed).
- Merged result: pytest 258 passed, 1 skipped; ruff clean; web tests 7/7, lint clean, build OK.
- Merged API run like the container (only the copied files, DB in a data folder, no Qwen reachable):
  - live mode: /health 200, /health/collectors 200, 26 companies listed, GM report JSON/PDF/Word all 200, written by the clearly marked fallback (no Qwen in the container).
  - snapshot mode: same 500 as slice 7 alone until the fixture is copied; with it, companies, investigation and PDF report all 200.
- Our files next to the DB (-forecasts.json, -companies.json, -graph.json, -coverage.json) land in /data with SIGNALMAP_DB=/data/signalmap.sqlite, so they survive restarts.

## Things that affect slice 6
1. Qwen in the deployed version: the container on Fly cannot reach Ollama on Phoenix's laptop, and a 512 MB shared-CPU machine cannot run Qwen. Deployed reports will always be fallback text. Local runs (our normal setup) are unaffected. For the demo, run locally with Ollama, or treat the Fly deploy as a backup.
2. Slower collection when a source is down: timeouts are now retried 3 times (15 s timeout each plus backoff), so a dead lane takes about a minute instead of 15 s. Our one-at-a-time collection queue for all companies could take noticeably longer on a bad day. Results are unchanged.
3. PDF font in the container: python:3.12-slim has no DejaVu/Arial, so our PDF falls back to Helvetica and non-Latin-1 characters (curly quotes, dashes) become "?". Fix: `RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*` in the Dockerfile. Word files are unaffected.
4. Ports: container listens on 8080; the web app defaults to 127.0.0.1:8010, so the deployed web needs BACKEND_URL set to the API URL. Local setup unchanged.
5. Env vars: no clash. Slice 7 adds SIGNALMAP_STALE_AFTER_HOURS; ours (SIGNALMAP_LLM_*, PREPARE_FORECASTS, AUTO_COLLECT, COMPANIES_FILE, PDF_FONT) are untouched.

## Hardcoded or not (follow-up, 3 Oct)
Slice 7's own new code is not hardcoded: /health and /health/collectors run real queries on the database, the monitor workflow calls the live endpoint, and the stale threshold is an env var.

The rest of the app in that branch is the team's 1 Oct main, without our slice 6 work. Hardcoded parts (file:line in the slice 7 zip):
- fly.toml:20 turns on SIGNALMAP_SNAPSHOT_MODE="true" by default. The deployed site then serves a saved GM file (tests/fixtures/automotive/general_motors_public_snapshot.json) as its only company.
- apps/api/main.py:240: in snapshot mode every company except general-motors returns 404.
- packages/collectors/signalmap_collectors/automotive_demo.py:151-155: fixed GM headline and summary text. main.py:186 has a fixed "Three public changes appeared within 30 days."
- "Worth investigating" labels: main.py:190, discovery.py:240, apps/web/app/page.tsx:26.
- packages/collectors/signalmap_collectors/interpretation.py:24-62: the "possible project" text is a rule tied to fixed source combinations (e.g. FCC + NHTSA + certificates = "Possible connected-product testing"). There is no LLM or Qwen anywhere in the branch.
- config/automotive-universe.json: a fixed list of 26 companies. There is no way to add a company (no POST /companies).
- automotive_live.py:25: SEC filer numbers typed in for 12 companies only.
- main.py:363 (_source_description): fixed text per source. That part is fine because it describes the source, not the company.
Dynamic in that branch: live collection from real sources (live mode), scores computed from the collected records (discovery.py:91), timelines from the database.

With our v18 merged in: Qwen writes all forecast text, any company can be added, SEC filers are looked up by name, and the wording is "possible upcoming activity". What stays hardcoded: fly.toml still defaults to the GM snapshot, so the deployed site would show only the saved GM data until SIGNALMAP_SNAPSHOT_MODE is set to "false".
