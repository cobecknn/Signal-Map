# SignalMap slice status, Thu 1 Oct 2026 (one week before the 8 Oct feature freeze)

Checked against the Master Reference (18 Aug) using the `1-10-2026.zip` snapshot. "Main" is the source of truth; "branch only" means the work exists on a teammate's branch but isn't merged.

**Tests on main:** 143 passed, 1 skipped (`pytest -q`). `ruff` is clean. All branches pass their own tests.

## The big picture
The handbook's definition of done is: create a profile → pick a topic → scan → scored timeline → cited report. Main has become a topic-free automotive "discovery" investigator instead, built on FCC, NHTSA, Cert Spotter CT, RDAP, Federal Register, SEC and ClinicalTrials data. There is no profile creation and no topic input. Only the noise filter is wired into the live app. The `profiles` and `relevance` packages are imported by nothing in the app.

## Per slice
| Slice | Owner | Verdict | Main gaps |
|---|---|---|---|
| 1 CT collection | Abir | Behind / largely superseded | `packages/collectors/ct.py` (crt.sh) is used only by its own test. The live CT path is the Cert Spotter adapter. Only 2 tests exist (target was 15+). There is no lastSeen field. The query URL may encode a space instead of a wildcard (inferred, not tested live). |
| 2 Noise filter | Ahmed | Mostly | v2 rules, a 200-record labelled corpus and explainable reasons are done and wired in. Precision is low: 0.125 on main, and 0.22 for the v3 tuning that exists only on the branch. Nothing is frozen, and the branch needs rebasing. |
| 3 Profiles and novelty | Zhuotong | Done as a library, not in the product | CRUD, baseline, novelty, ADR-0002 and import/export are all done. Validation hardening is branch only. There are no profile routes or UI, and the app uses its own history-based novelty in `discovery.py`. |
| 4 Relevance | Andrew | Behind | The scorer is still a `0.1.0-stub` with a fixed 0.5. There are 0 enforced regression cases, no rules, no approach ADR and no calibration. The interface-contracts doc is still a draft. Topic scoring may be obsolete now that the app has no topic (inferred). |
| 5 Secondary sources | Ibrahim | Mostly | The GitHub, jobs and RDAP collectors, time-window correlation and source notes are done. GitHub and jobs aren't in the live collection. The `/records` page is branch only, on an older base. |
| 7 Infra / CI | Ben | Behind on main | CI is done (pytest, ruff, web test/lint/build). There is no deployed URL on main, so the 4 Sep milestone was missed there. Docker/Fly deploy, ADR-0003, collector monitoring, the end-to-end integration test and retry logic are all branch only. There is no scheduled collection or coverage reporting. The compliance register lacks FCC, NHTSA, Federal Register and SEC. The security notes are a stub. |
| 6 Reporting / timeline UI | Phoenix | Patch ready | See `slice6-reporting.patch`. A clustered timeline view is still not built. |

## Cross-cutting
- ADRs: 2 on main (0001, 0002) and 1 on a branch (0003), all marked "proposed". The handbook expects about 3 per person.
- Storage is SQLite, not the Postgres named in ADR-0001. ADR-0003 explains the change, but only on the branch.
- Tests use fixtures, never live APIs (done).

## Biggest risks for the freeze
1. There is no deployed URL and no integration test on main. The fix sits on the slice 7 branch, which needs a rebase.
2. The demo path doesn't match the handbook's definition of done, because there is no profile, topic or relevance scoring. The team should either wire slices 3 and 4 in or write an ADR that re-scopes them this week.
3. Four unmerged branches (slices 2, 3, 5 and 7), three of them on old bases, risk last-week merge conflicts.
4. Relevance is still a stub, and filter precision is low.
5. Compliance notes are missing for the sources the demo actually uses. The handbook calls compliance "the hardest question anyone can ask you".
