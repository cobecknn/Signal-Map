# SignalMap web

The Next.js investigation interface includes the signal feed, companies, source guide, company-history chart, evidence timeline, record drawer, correlation explanation, inference boundary, and noise-reduction detail.

From the repository root, use `npm run dev` to start this app and FastAPI together. The API uses port 8010 because port 8000 is commonly occupied by other local tools. Use `npm run dev:web` only when the API is already running. `BACKEND_URL` or `SIGNALMAP_API_URL` can point the server-side client and runtime proxy at another backend.

Every conclusion is linked to normalised evidence. Live evidence-store discovery is the default. The General Motors snapshot remains available only when `SIGNALMAP_SNAPSHOT_MODE=true` is explicitly set for fixture testing.

Run collection-result regression tests with `npm --workspace apps/web test` using Node 22.6 or later. These tests cover complete, partial, failed, and malformed responses without contacting public sources.
