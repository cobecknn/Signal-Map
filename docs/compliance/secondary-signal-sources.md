# Secondary signal source notes

## Evidence position

These sources enrich stronger public-record events. GitHub and careers data are voluntary:
their presence may corroborate a lead, but their absence says nothing about company activity.
RDAP records show domain state and dates, but redaction and intermediaries often prevent reliable
ownership attribution. The implementation therefore labels RDAP attribution as unverified and
caps GitHub-plus-jobs-only clusters at low investigative strength.

The scheduled collector saves a small baseline for each GitHub organisation and careers board.
This lets it report real changes instead of listing the same repositories and jobs as new every
time. It also records when a job disappears. The official source date and the date SignalMap first
saw the record are kept separately.

Time matching uses the date reported by the source. The first-seen date is shown separately so a
late collection run does not make an old repository, job or domain look new. Theme matching only
reports words that appear in more than one source. It does not invent a topic when the records do
not share one.

## GitHub REST API

- Data used: public organisation repositories and public releases.
- Official documentation: https://docs.github.com/en/rest/repos/repos
- Access: public REST requests. A free `GITHUB_TOKEN` can raise the rate limit.
- Handling: send the documented API media type and user agent; cache responses for tests.
- Changes: save repository descriptions, topics and release IDs between runs.
- Limitation: private development and non-GitHub activity are invisible. No absence inference.

## Greenhouse Job Board API

- Data used: publicly published board jobs.
- Official documentation: https://developers.greenhouse.io/job-board.html
- Access: public GET endpoint identified by a company's board token.
- Handling: retain the canonical posting URL and provider job ID.
- Changes: report new, changed and removed postings against the saved board baseline.
- Limitation: only roles the company elects to publish through that board are visible.

## Lever Postings API

- Data used: publicly published site postings.
- Official documentation: https://github.com/lever/postings-api
- Access: public GET endpoint identified by a company's Lever site name.
- Handling: retain the hosted posting URL and provider job ID.
- Changes: report new, changed and removed postings against the saved board baseline.
- Limitation: internal hiring, recruiters, contractors and other platforms are invisible.

## RDAP

- Data used: domain name, registration event, status and registrar name.
- Standards: https://www.rfc-editor.org/rfc/rfc9083.html
- Bootstrap service: https://data.iana.org/rdap/dns.json
- Access: HTTPS RDAP lookup; bootstrap/registry rate limits apply.
- Handling: do not surface registrant contacts or residential addresses. Attribution remains
  unverified unless a separate authoritative company-domain relationship is supplied.

Every scheduled GitHub, jobs and RDAP lookup writes a simple source-health result. Failed requests
remain visible through the health endpoint instead of disappearing silently.
