# Source link check

The catalog link check ran on 19 August 2026.

Sixty one different official links were checked. Fifty two returned a normal success or redirect response. Nine official pages blocked the automated check with a 403 response:

* AusTender home page
* Three SEC guidance and API pages
* Two FTC merger pages
* SEC Form D page
* SEC Form 8-K file
* NHTSA vehicle manufacturer page

These are not treated as working machine feeds based on this check. The SEC data endpoint used by the collector is separate and must use a clear contact in its user agent. AusTender, FTC and NHTSA need a manual browser check before a live collector is approved.

Broken links found during the first check were replaced with current official pages for IANA RDAP, The Gazette, TED, NSW Planning, EPBC, ACCC, USPTO, PPSR and Companies House charges.
