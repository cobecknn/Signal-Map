# relevance - slice 4 (Andrew)

This package checks whether a signal matches the topic chosen by the user. Clear keyword and pattern rules come first. Optional model support can be added later.

Also owns: interface contracts (`docs/contracts/`) and review of every PR.

## Design commitments

- Pure Python with no framework dependency
- Every ScoredSignal is explainable: `reasoning` and `ruleHits` populated for every signal, `scorerVersion` stamped so conclusions trace to a specific version of a specific rule
- Keep a set of example signals and expected results so every rule change can be checked.

## Status

The current stub returns a fixed middle score so the report work can continue. Clear scoring rules should replace it before optional model support is considered.

## Run the tests

```bash
pytest packages/relevance -q
```
