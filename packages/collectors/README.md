# Collectors

Abir owns certificate collection. Ibrahim owns the other public sources.

## Main public records

SignalMap starts with records that a company, buyer, regulator, or public service has to publish for a covered activity. The first source list includes company registers, official notices, planning applications, buying opportunities, acquisition reviews, selected SEC forms and certificate logs.

The checked list is in `config/sources/catalog.json`. Read `docs/research/public-source-review.md` before adding another source.

## Supporting clues

GitHub, Greenhouse, Lever and RDAP are still collected. They can support a lead, but they cannot prove a company plan by themselves. Missing records do not prove that nothing happened.

## How records are handled

Every collector keeps:

* the original public record or its saved raw content
* a hash so the same content is stored once
* the official source link and dates
* the company name exactly as it appeared
* the company role, such as applicant, buyer, target or issuer
* a clear split between the fact and any possible meaning

The SQLite prototype keeps old versions, checkpoints, supporting-source baselines and source run health. Database files are not committed.

## Run the tests

```bash
python -m pytest packages/collectors/tests -q
```

Tests use saved samples and do not call live services.
