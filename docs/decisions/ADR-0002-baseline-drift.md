# ADR-0002: Update hostname baselines after review
**Date:** 2026-09-03 | **Author:** Zhuotong | **Status:** proposed

## Context
A novel hostname may later become a normal part of a company's infrastructure. Adding it immediately could let noise change future results, while never adding it would repeatedly report the same hostname as novel.

## Options considered
1. **Add every novel hostname automatically** - simple, but unverified observations can pollute the baseline.
2. **Keep the baseline fixed** - reproducible, but accepted hostnames remain novel forever.
3. **Add a hostname after review** - requires a review step, but keeps unverified data out of the baseline.

## Decision
Use option 3. A novelty check is read-only. After a hostname is reviewed, it can be promoted into the company's baseline with a new `baselineVersion`.

## Rationale
Review protects later results from noisy observations, and the version change makes each novelty result traceable to the baseline used for that decision.

## Consequences
The pipeline needs a review or approval step before promotion. Until persistence is implemented, baseline data exists only for the lifetime of the process.

## Revisit if
The team defines a trusted source or rule that can safely promote hostnames automatically.
