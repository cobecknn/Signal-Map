# api

Python FastAPI backend: routes for profiles, scans, timelines and report export, plus scheduled collection jobs. The jobs run in batches, as recorded in ADR-0001. Postgres is planned for storage.

## Current evidence API

The first working API uses SQLite so the team can run it without paid services. Key routes:

* `GET /discoveries` derives the queue, scores and company cards from stored evidence.
* `GET /companies/{company_id}/investigation` derives charts, filter counts and explanations.
* `POST /collection` starts collection in the background; add `company_id` to select a company.
* `GET /collection` shows progress, completion, and source failures.
* `GET /health` shows record counts and the last run for each source.
* `GET /sources` shows the checked public source list. Add `early_only=true` to hide later and rejected sources.
* `GET /timelines/{entity_ref}?company_name=...` shows cited records and evidence groups for one company.

An empty live database collects automatically at startup. Set `SIGNALMAP_AUTO_COLLECT=false` to opt out. Use a single API worker per local database. Existing data is reused, and the UI can start another collection.

For the standalone sample timeline:

```bash
python -m scripts.run_public_evidence_demo --database signalmap-demo.sqlite
SIGNALMAP_DB=signalmap-demo.sqlite uvicorn apps.api.main:app --reload
```

The SQLite store is for the prototype. A later platform task can move the same event format to Postgres without changing the collectors.
