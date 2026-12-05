# A2-2 section notes (point form, not text to submit)

These are facts and points to make in your own sentences. Check each one against its source. Source key: [RC] = signalmap-review/report-check-3oct.md, [EX] = SignalMap_Local_LLM_Explainer.pdf, [S7] = slice7-check-3oct.md, [SS] = slice_status_1oct.md, [CR] = slice6_code_review.md, [SR] = sources-readiness.md.

## Introduction
- Slice 6 = report generation + timeline UI, `apps/web/`, `packages/reporting/` [CR]
- 1 Oct starting point: `packages/reporting` README only; no narrative, citations, export, web tests [CR]
- Feature freeze 8 Oct; demo 22–23 Oct
- Scope in: report object, citations, disclaimer, LLM wording + fallback, PDF/Word export
- Scope out: collectors, noise filter, scoring weights, deployment (teammates' slices)

## 1. Empathise
- Persona idea: competitive-intelligence analyst / product strategist watching a rival (state: hypothetical)
- Says: "what is this company about to launch?", "where did that come from?"
- Thinks: forecasts are often guesses; one record means nothing
- Does: checks filings, certificates, regulators by hand; cross-checks sources
- Feels: pressure to be early; fear of acting on wrong info
- Risk if wrong: bad business decision; someone trades on it (team Q&A question you own)
- Real signal you have: your own reaction to the Ford page, "where is the trends" (a user-style need)

## 2. Define (candidate requirements)
- R1 every claim traceable to a numbered public record
- R2 numbers in text equal the computed numbers
- R3 uncertainty shown honestly; estimates never read as confirmed plans
- R4 report still produced when the model is off or fails
- R5 trends understandable and consistent with the data shown
- R6 web, PDF and Word show the same content
- R7 (optional) no record data sent to a hosted service
- Keep separate: "user needs reliability" vs "we chose Qwen on a GPU"

## 3. Ideate
- Options: (A) fixed-rule text only; (B) hosted LLM API; (C) local LLM writing freely; (D) code computes facts, local LLM words them, checks + retry + fallback [EX s3–4]
- Criteria: reliability, cost, hardware, privacy, explainability, maintenance
- A: reliable, cheap, explainable; but stiff wording ("The public records report that The FCC lists...") [RC item 6]
- B: good wording; needs API key, cost, data leaves machine
- C: fluent; can invent records/numbers; hard to trust
- D: chosen; numbers exact; wording checked; labelled fallback [EX]
- Hardware fact: 16 GB VRAM; qwen2.5:14b-instruct-q6_K uses ~13–14 GB [EX s1]
- Team input: only where you have evidence (Ben's slice 7 merge; teammates' UI)

## 4. Prototype
- Versions: v2–v8, v15–v18 patch files; v15→v18 touches 24 files incl. `report.py`, `narrative.py`, `llm.py`, `export.py`, tests
- Pipeline: collect → filter/group → group across sources → score/trend → prompts → Qwen → checks → report object → web / PDF (fpdf2) / Word (python-docx) [EX s2]
- Model settings: temperature 0.2, 900 tokens max, 120 s timeout, `SIGNALMAP_LLM=off` switch [EX s1]
- Checks: vague headline, citations to non-existent records, changed numbers, routine filings cited [EX s4]
- Fallback: fails twice or Ollama off → fixed rules, labelled "Written from fixed rules"
- Descriptions: 6 records per call, max 40 per report [EX s3]
- Built on teammates' work: existing investigation UI, evidence drawer; merged with Ben's slice 7 (one conflict in `main.py`) [S7]
- Branches page 3 Oct: slice-6 branch 0 ahead of main (don't claim as authorship)

## 5. Test
- Automated: no test calls Qwen (off switch / fake model) [EX]
- Merged with slice 7: 258 passed, 1 skipped; ruff clean; web tests 7/7; build OK [S7]
- Manual: GM + Ford, PDF and Word, 3 Oct [RC]
- Verified working: PDF = Word content (R6); disclaimer present; GM key records real; fallback labelled (R4)
- Defect corrected: trend "usual 0.0 a month" vs 3–13/month in table → later "usual 6.2 a month over previous 12 months" (R5) (confirm the date)
- Known limitations: Ford key records wrong-company ("Lincoln" → MIT Lincoln Laboratory; "ford" → Stanford, Ashford, Bradford...) (R1 passes formally, conclusion wrong); Qwen invented "shareholder meeting materials" for 3 Ford 8-Ks (R2/R1); only newest 40 items get LLM text; missing space before "Record text:" [RC]
- Forecasts list screenshot: GM 59/100 Medium; Ford/Toyota "No grouped signal yet" (R3)

## 6. Analysis
- Scaling: one GPU, sequential inference; vertical only for model; reports cached per company → read-heavy
- Deployment: Fly container can't reach local Ollama → deployed reports always fallback; slim image lacked PDF fonts [S7]
- Complexity: code steps grow with records; LLM calls bounded (≤40 items / 6 per call ≈ 7 calls + outlook + analysis)
- Security: localhost only, no API key; record text from public sources enters prompts → prompt injection risk; system prompt bans naming people and advice [EX s1]
- Score: weighted heuristic (closeness 25%, sources 30%, history 20%, same subject 25%; <45 low, <70 moderate) [EX s2]; not a calibrated probability; "Moderate chance" wording may mislead
- Inputs: noise filter precision 0.125 on main [SS]; wrong-company matching upstream
- Core reflection: checking a citation exists ≠ checking it supports the claim
- Next: entity resolution (exact NHTSA make match, grantee exclusions) [RC]; claim-vs-evidence check; server-side model or hosted fallback for deployment
- Self-reflection: your own (falling behind by Week 9, how you recovered, how you used AI)

## Conclusion
- Achievement / limitation / next step (the central argument)
