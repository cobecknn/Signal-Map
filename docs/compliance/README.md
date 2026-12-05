# Source checks

Ben owns the final source rule and privacy review. Ibrahim records the access facts while building collectors.

Each live source needs a short note that answers:

* Why does this record exist?
* Is it public before the covered activity?
* How do we access it?
* Can we cache and show it?
* What is the request limit?
* Which personal fields do we leave out?
* What can the record prove, and what can it not prove?

The broad source answers are in `config/sources/catalog.json`. The collection limits are in `config/collection-policy.json`.

## Current collector state

| Source | Access | State |
| --- | --- | --- |
| Federal Register | Free official API | Live |
| Companies House | Free official API key | Live when a key is set |
| Selected SEC forms | Free official data endpoint | Live when a CIK is set |
| GitHub | Free public API | Live supporting clue |
| Greenhouse and Lever | Free public job board endpoints | Live supporting clue |
| RDAP | Free public lookup | Live supporting clue |
| Certificate logs | Saved sample parser | Live collector belongs to Abir |
| NSW Planning | Free official API | Live, but the feed has no applicant name |
| AusTender | Free official RSS | Live metadata only, without tender descriptions |
| ACCC acquisitions | Free official register | Live bounded listing collector |

Do not scrape LinkedIn. Do not bypass logins, blocks, rate limits, CAPTCHAs or paid access.
