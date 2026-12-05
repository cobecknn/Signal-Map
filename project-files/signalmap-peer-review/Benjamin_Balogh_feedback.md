# Peer feedback: Benjamin Balogh (Ben), slice 7, infrastructure, CI and reliability

## 1. What Benjamin did well

Ben set up the foundations the rest of us built on. In Week 4 he created the GitHub repository, added all seven members, protected `main` and put CI in place, so from the first sprint every pull request was checked automatically. By Week 9 that CI ran pytest, ruff, and the web app's tests, lint and build, and it caught problems before they reached `main`.

His slice 7 branch (deploy-and-reliability) is well engineered. It adds a Dockerfile and Fly.io config with an ADR (ADR-0003) explaining the decision, a `/health` endpoint that really queries the database and returns 503 when it can't, a `/health/collectors` endpoint that reports which data sources are stale, a scheduled GitHub workflow that monitors the collectors, and an HTTP client with retries, jittered backoff and a per-host circuit breaker. He also wrote an end-to-end integration test and HTTP client tests, and the branch passed 158 tests with a clean lint. None of his own code is hardcoded: health checks run real queries and the stale threshold is an environment variable. His changes also merged cleanly with my slice 6 work apart from one small conflict in `main.py`.

## 2. What I learned from Benjamin

I learned how much reliability work sits behind a "working" demo. His circuit breaker and retry logic showed me why a pipeline that depends on several public sources needs to fail gracefully when one of them is down, and his health endpoints showed me the difference between "the server is up" and "the server is actually able to serve data". Reading ADR-0003 also showed me the value of writing down why an infrastructure choice was made, not only what was done.

## 3. Areas for improvement

### i) Approaching tasks differently for a better group result

The biggest issue was timing and integration. Most of Ben's slice 7 work (the deployment, monitoring, integration test and retry logic) stayed on his branch rather than reaching `main`. As of 1 October there was no deployed URL on `main`, so the 4 September milestone for a public URL was missed, and scheduled collection and CI coverage reporting were not done. The compliance register was also missing FCC, NHTSA, Federal Register and SEC, and the security notes were still a stub.

Because the work sat on a branch for a long time, it was built against an older picture of the app and wasn't tested together with the other slices. For example, the container his Dockerfile builds was broken in its default snapshot mode: the snapshot data file lives under `tests/fixtures/`, which the Dockerfile doesn't copy, so the company and report pages returned errors while `/health` still reported "ok". Merging smaller pieces earlier, and running the full app inside the container before opening the PR, would have caught this and given the rest of us a deployed environment to test against weeks sooner.

The deployment also defaults to snapshot mode with a single saved GM data file, so the public site would only ever show one company. Defaulting to live mode, or at least documenting the switch clearly, would make the deploy represent the real product.

### ii) How behaviour affected the group, and the benefits of changing it

Ben owned infrastructure that every other slice depends on, so delays in his area had knock-on effects. Without a deployed URL and scheduled collection on `main`, the rest of us could only test locally and couldn't see how our slices behaved in the real environment, and some integration questions (such as the PDF fonts missing in the slim container, the port the web app expects, and the fact that the cloud machine can't reach a local Qwen model) only came up late in the project. He also owned pitch slide 9 (The Team), which was still empty in the exported pitch deck.

If Ben shared progress more often, pushed work to `main` in small reviewed steps and flagged blockers early at the Friday workshops, the team could have planned around infrastructure gaps instead of discovering them at merge time. That would reduce last-minute pressure on everyone and make his strong technical work much more visible in the shared history, which is assessed individually.

## 4. Improving in the remaining project and future teamwork

- Get slice 7 merged into `main` now, with the two small fixes: copy `tests/fixtures/automotive` into the image (and un-ignore it in `.dockerignore`), and install `fonts-dejavu-core` so PDF reports render properly.
- Set `SIGNALMAP_SNAPSHOT_MODE` to `false` by default, or document clearly how to switch, and set `BACKEND_URL` for the deployed web app.
- Turn on the collector monitor by setting the `SIGNALMAP_API_URL` repository variable once the deploy is up.
- Finish the compliance register entries for FCC, NHTSA, Federal Register and SEC, and fill in the security notes before the final submission.
- In future teams: break infrastructure work into small milestones, merge each one as soon as it is green, and post a short weekly status so teammates who depend on the platform know what they can rely on.

Overall, Ben's technical quality is high, and with earlier integration and more regular communication his contribution would have had an even bigger impact on the group result.
