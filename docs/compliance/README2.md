[README.md](https://github.com/user-attachments/files/31788717/README.md)
# Compliance register

Per-source record of what SignalMap collects, why that source is public, the terms
under which we access it, our rate limiting, and what we have deliberately chosen
not to collect.

Owner: Ben (slice 7 — infra, CI/CD, scheduling, testing, compliance)
Status: in progress — one section per source, reviewed each sprint.

## Project-wide rules

These apply to every source without exception.

- **No active scanning.** No port scans, no vulnerability probing, no crawling of
  target infrastructure. SignalMap reads public registers. It never touches a
  target system.
- **No scraping against terms.** In particular, no LinkedIn. Job data comes from
  company careers endpoints that publish structured JSON by design.
- **No credentials, no authentication bypass, no paywalled sources.**
- **Aggregate, never exploit.** We surface that something changed. We never assess
  whether anything is vulnerable, and we never report a security weakness as a
  feature.
- **Companies only, never individuals.** No tracking of named employees. Hiring
  signals are aggregate counts by role and specialty.
- **Every claim cites its raw record.** The user always sees the underlying public
  record. No unsourced inference.
- **Explicit non-advice framing.** Reports describe public records and their
  timing. They do not predict, recommend, or advise. A disclaimer appears on every
  generated report.

---

## 1. Certificate Transparency logs — crt.sh

**What it is.** A searchable index of Certificate Transparency logs, operated by
Sectigo. Returns certificates issued for a given domain, including Subject
Alternative Names, issuance dates and issuing CA.

**Why it is public.** Certificate Transparency is standardised in RFC 6962.
Publicly trusted certificate authorities are required to log certificates to
public, append-only, Merkle-tree-based logs before browsers will trust them. The
logs exist specifically to be read. Querying them is the intended use and is
entirely passive — it involves zero contact with the subject of the certificate.

**Access.** `https://crt.sh/?q=%.<domain>&output=json`. No API key, no account, no
authentication.

**Rate limit.** Unpublished but real. Excessive concurrent requests result in
temporary blocks. crt.sh is a free community resource, so our discipline is:
one request at a time per domain, exponential backoff on failure or timeout,
aggressive caching of responses, and no repeat polling of a domain within the
scheduled collection window. Development and CI run against cached fixtures in
`tests/fixtures/`, never against the live endpoint.

**Deliberately not collected.** We do not retrieve or store private keys,
certificate contents beyond the public metadata, or any material that is not
present in the public log entry. We do not attempt to resolve or connect to any
hostname discovered in a certificate.

---

## 2. Certificate Transparency — SSLMate Cert Spotter API

**What it is.** A REST API over Certificate Transparency log data. Used as a
fallback when crt.sh is slow or unavailable.

**Why it is public.** Same basis as above — RFC 6962 mandated public logs. Cert
Spotter provides an indexed interface over that public data.

**Access.** REST API, free tier, requires an API token. Token stored as a
repository secret, never committed.

**Rate limit.** Free tier is rate-limited by the provider. On hitting the limit we
back off and retry after a minute. Used as a fallback rather than the primary
source to stay well inside the tier.

**Deliberately not collected.** As above. We use it for the same certificate
metadata and nothing further.

---

## 3. GitHub public API

**What it is.** Public repository activity for a named organisation — new
repositories, releases, topics, and description changes.

**Why it is public.** GitHub publishes this data through a documented public API
intended for third-party consumption. Only public repositories are visible; we
never request or access private repository data.

**Access.** REST and GraphQL API with an authenticated token. Token stored as a
repository secret.

**Rate limit.** Authenticated requests have generous documented limits. We stay
inside them through scheduled batch collection rather than continuous polling,
and we cache responses.

**Deliberately not collected.** No private repositories. No individual contributor
tracking — we record organisation-level activity, not who committed what. No
issue or pull request content.

---

## 4. Job postings — Greenhouse and Lever public endpoints

**What it is.** Open role listings published by companies through their applicant
tracking systems, used to detect hiring bursts in a particular specialty.

**Why it is public.** Greenhouse and Lever publish structured JSON job board
endpoints per company, by design, so that companies can syndicate their own
listings. This is the company publishing its own recruitment information.

**Access.** Documented public JSON endpoints per company. No authentication.

**Rate limit.** Scheduled collection only, one request per company per run, cached.

**Deliberately not collected.** We do not scrape LinkedIn or any platform whose
terms forbid automated collection. We do not collect applicant data, recruiter
names, or any individual's information. Hiring signals are aggregate counts by
role and specialty only.

---

## 5. Domain registration — RDAP

**What it is.** Registration data for domains, used to detect newly registered
domains associated with a company.

**Why it is public.** RDAP is the successor to WHOIS and is a public, structured
registration data access protocol. Registries publish it as a matter of policy.

**Access.** Public RDAP endpoints. No authentication.

**Rate limit.** Scheduled collection, rate-limited, cached.

**Deliberately not collected.** Where registration records contain personal
information about a registrant, we do not store or display it. We record the fact
and date of registration, not the registrant.

---

## 6. DNS

**What it is.** Resolution of hostnames discovered in other sources, where needed
to confirm a hostname is live.

**Why it is public.** DNS is a public lookup service.

**Access.** Public resolvers only. Resolution only — never probing, never
connecting to the resolved host.

**Rate limit.** Rate-limited and documented. Resolution is performed sparingly and
only where it materially affects a signal.

**Deliberately not collected.** No zone transfers. No brute-force subdomain
enumeration. No connection of any kind to a resolved address.

---

## Sources considered and rejected

- **LinkedIn.** Terms forbid automated collection and the legal position is
  contested. Company careers endpoints provide the same signal legitimately.
- **Any paywalled or credentialed dataset.** Out of scope by project rule.
- **Active internet scanning (e.g. self-operated port or service scanning).**
  Would make SignalMap a reconnaissance tool rather than a business intelligence
  tool, and is explicitly excluded.

---

## Review

This register is reviewed at each sprint retrospective. Any new source must have a
section here, agreed by the team, before collection begins.
