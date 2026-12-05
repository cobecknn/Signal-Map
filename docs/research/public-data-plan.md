# Public data plan

SignalMap should collect records that appear because a company, buyer, regulator, or service has to publish them. It should not collect every public page it can find.

## What we collect first

The first working set covers different kinds of evidence:

1. Certificate logs for public internet setup
2. Company and business name records for legal identity
3. Federal notices for applications and proposed decisions
4. Planning or environment applications for proposed physical work
5. Public buying opportunities for planned government work
6. Acquisition registers for proposed company purchases

GitHub, public job boards and RDAP stay in the system. They support stronger records, but they do not create strong claims by themselves.

## Keeping costs low

The prototype uses official free APIs, feeds and bulk files. A free account or free API key is acceptable. Paid search products are not part of the first build.

We cache each raw response once and keep a hash so the same data is not saved twice. Large bulk files stay outside Git. The store keeps the fields needed for evidence and does not keep private contact details.

This is cheaper and safer than copying whole websites. It also means a result can be checked later even when the live source changes.

## What an alert means

An alert starts with an observed fact from an official record. Records can be joined only when the company link and dates make sense. Two websites copying the same notice count as one source.

The report may say that records appeared together and may point to an activity. It must not say a product is confirmed unless the official record says that directly.
