# Public source review

Checked on 19 August 2026.

## What is in the list

The catalog has 35 source entries across 32 source groups.

| Tier | Count | Use |
| --- | ---: | --- |
| A | 13 | Strong public evidence for a covered activity |
| B | 12 | Useful with a clear limit or gap |
| C | 5 | Background only |
| D | 5 | Rejected as main evidence |

Fourteen entries are verified, twelve are researched, two still need research, five are rejected, and two are saved for later industry work. Twenty entries can take part in early activity checks.

## Sources rejected as main evidence

* US HSR merger filings are required but confidential.
* SEC Form D usually appears after the first sale.
* SEC Form 8-K usually appears after the event.
* Broad customs and manifest data does not have proven public access and reuse.
* GitHub, jobs, social posts and company pages are optional. GitHub and jobs remain supporting clues.

## Gaps still open

* NSW Planning has a working free feed, but it does not include applicant names. It cannot be used as company evidence without a separate public link.
* AusTender has a live official RSS collector. The Department of Finance lists the exact feed as a daily data.gov.au resource under CC BY 3.0. SignalMap keeps titles, dates and official links only. Detail pages currently return an AWS browser challenge to the normal collector, so buyer enrichment is disabled and neither buyer nor future supplier is guessed.
* The ACCC acquisitions register has a live bounded collector. It keeps notification metadata, status, stage, acquirer names and target names, while excluding long descriptions that may contain third-party material.
* WARN notices have no complete US feed. A state source must be chosen.
* Public licence registers vary by local authority and are not ready for collection.
* Some SEC, FTC and NHTSA guidance pages block automated link checks and need a manual browser check.

## Recommended collector order

1. Federal Register. It is free, documented, live, and proves the notice path.
2. Companies House. It has strong public company IDs and a free key.
3. SEC selected forms. It is free and can show an offering or vote before it happens.
4. Certificate logs. They are broad and timely, but domain ownership still needs care.
5. NSW Planning. It gives rich proposals before approval, but company matching needs another public link.
6. ACCC acquisitions. The live register collector gives explicit acquirer and target roles before a covered deal closes.
7. AusTender. The live RSS feed shows public buying opportunities, but detail-page buyer enrichment must stay disabled until there is an approved repeatable access method.

## Free access needed later

* Companies House uses a free API key.
* IP Australia uses a free developer account or key.
* SAM.gov uses a free API key if the team chooses it instead of AusTender.
* SEC needs a real team contact in the user agent, not a secret key.

Do not put keys or contact details in Git. Use environment variables on the machine or host.

## Team choices needed

* Approve the source list and the rejected-source decisions.
* Choose whether the first demo is Australia focused or uses the strongest source from several countries.
* Choose the first three companies and record their public IDs.
* Approve the 1 GB raw cache and one year default retention.
* Approve any HTML collection only after the source rules are checked.
