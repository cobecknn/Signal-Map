# Running the free collectors

SignalMap can run without paid data services. Some official services still need a free key or account.

## Before a live run

1. Copy `config/targets.example.json` to `config/targets.local.json`. Git ignores this file.
2. Replace the sample company with the companies the team agreed to monitor.
3. Set `SIGNALMAP_CONTACT` to a team contact email. The SEC requires a clear user agent.
4. Set `COMPANIES_HOUSE_API_KEY` only if a target uses Companies House. The key is free and must stay out of Git.
5. Check the source list before adding another source.

Run collection with:

```bash
python -m scripts.collect_targets --targets config/targets.local.json --database data/signalmap.sqlite
```

Run the API with:

```bash
SIGNALMAP_DB=data/signalmap.sqlite uvicorn apps.api.main:app
```

## What is live now

The scheduled runner can use these free sources:

* Federal Register notices
* Companies House search with a free key
* selected SEC offering and shareholder forms
* NSW planning applications
* public GitHub organisations and releases
* Greenhouse and Lever public job boards
* RDAP domain records

The NSW planning feed is live, but it does not include applicant names. It can support known site or application checks and must not be guessed onto a company. The AusTender RSS collector is live and stores feed metadata and official links only. The Department of Finance lists this feed on data.gov.au under CC BY 3.0. Automated detail lookup is disabled because the normal collector receives a browser challenge. It does not copy tender descriptions or guess a buyer or future supplier. The ACCC register collector is live and stores case metadata plus explicit acquirer and target names. It excludes long descriptions that may contain third-party material.

## Storage rules

The raw cache is limited to 1 GB by default. A single record is limited to 5 MB. The same content is stored once, and older changed versions are kept. Database files and downloaded bulk data are ignored by Git.

Do not copy whole websites. Use an official API, feed or bulk file when available. Do not keep personal email addresses, phone numbers, residential addresses, dates of birth or payment details.
