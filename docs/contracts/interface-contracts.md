# Interface contracts

**Owner: Andrew (slice 4).** To be agreed in the Friday 21 Aug meeting before any real code. Shapes are illustrative; the point is each owner codes against a fixed contract and stubs everything else.

Every conclusion must point to the rule version that produced it. The version fields help the team answer, "How do you know?"

## CompetitorProfile (slice 3 → all)

```json
{ "profileId": "", "companyName": "", "aliases": [], "rootDomains": [],
  "githubOrgs": [], "careersEndpoints": [], "createdAt": "" }
```

## RawObservation (slices 1, 5 → slice 2)

```json
{ "obsId": "", "profileId": "", "source": "ct | github | jobs | rdap | dns",
  "observedAt": "", "firstSeen": "", "payload": {}, "sourceUrl": "", "rawRecordRef": "" }
```

## FilteredSignal (slice 2 → slice 3)

```json
{ "obsId": "", "kept": true, "filterReasons": [], "filterVersion": "" }
```

## NoveltyResult (slice 3 → slice 4)

```json
{ "obsId": "", "isNovel": true, "baselineVersion": "", "similarKnown": [] }
```

## ScoredSignal (slice 4 → slice 6)

```json
{ "obsId": "", "topic": "", "relevanceScore": 0.0, "confidence": 0.0,
  "reasoning": "", "scorerVersion": "", "ruleHits": [] }
```

## CompanyTimeline (slice 6 output)

```json
{ "profileId": "", "topic": "", "generatedAt": "", "windowStart": "", "windowEnd": "",
  "clusters": [ { "theme": "", "signals": [], "strength": 0.0, "dateRange": "" } ],
  "narrative": "", "citations": [ { "obsId": "", "sourceUrl": "", "observedAt": "" } ],
  "disclaimer": "" }
```

## Open questions for Friday

- Field types and required/optional status per shape
- Error/empty semantics: what does a collector return when a source is down?
- ID scheme (`obsId` uniqueness across sources)
- Versioning format for `filterVersion` / `baselineVersion` / `scorerVersion`
