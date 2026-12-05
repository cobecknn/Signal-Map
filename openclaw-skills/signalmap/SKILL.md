---
name: signalmap
description: Query SignalMap company investigations, inspect observed public records, explain deterministic correlation and filtering reasons, and produce evidence-cited research briefs. Use for questions about monitored-company activity; do not use it to make predictions or treat inferred activity as fact.
---

# SignalMap Research Skill

Use SignalMap as an evidence browser for public traces of company activity. The local API runs at `http://127.0.0.1:8000`; set `SIGNALMAP_URL` for another deployment.

```python
from sm_query import SignalMapClient

async with SignalMapClient() as signalmap:
    companies = await signalmap.companies()
    investigation = await signalmap.investigation("general-motors")
```

## Workflow

1. List companies before assuming a company ID.
2. Load ranked discoveries before selecting a company.
3. Load the company investigation.
4. Lead with the observed records and the company-history comparison.
5. Explain correlation using only the returned reasons, source families, and time window.
6. Present `interpretation` as a possibility and preserve its `notClaimed` limits.
7. Cite an event with its `eventId`, source label, observed timestamp, and record URL. State whether `collectionMode` is a cached public snapshot or live collection.
8. Use captured fields or the raw-content hash to answer “how do you know?”

## Boundaries

- Observed claims are evidence; correlated grouping and possible explanations are analysis.
- Never turn an inference into a company announcement, product name, launch date, probability, or certainty.
- Never infer meaning from the absence of a record.
- Do not add unsupported facts to the evidence set.
- A cached public snapshot contains real fetched records but is not live; always preserve its collection timestamp and label.
- SignalMap uses public data only. Do not scan company systems, bypass authentication, track named individuals, or infer private repository activity.

## Useful API calls

```python
await signalmap.health()
await signalmap.discoveries()
await signalmap.companies()
await signalmap.investigation("general-motors")
await signalmap.sources()
await signalmap.observed_evidence("general-motors")
```

When writing a brief, keep the order: company baseline → observed events → why grouped → possible interpretation → not claimed → citations.
