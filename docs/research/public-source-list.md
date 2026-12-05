# Public source list

This list says what each source can tell us and whether it belongs in early activity checks.
GitHub, jobs and domain data are still useful, but weak clues cannot prove a company plan.

| Source | Family | Place | Tier | Early use | State |
| --- | --- | --- | --- | --- | --- |
| ASIC business names register | `business_name_register` | AU | A | yes | researched |
| Certificate Transparency logs | `certificate_transparency` | Global | A | yes | verified |
| Companies House register | `company_register` | GB | A | yes | verified |
| NSW Online DA data | `development_application` | AU-NSW | A | yes | verified |
| TED direct award notices | `direct_award_prenotice` | EU | A | yes | verified |
| EPBC referrals | `environmental_review` | AU | A | yes | verified |
| ACCC acquisitions register | `merger_control_notification` | AU | A | yes | verified |
| The Gazette notices | `official_gazette` | GB | A | yes | verified |
| AusTender opportunities | `procurement_opportunity` | AU | A | yes | verified |
| Federal Register API | `regulatory_docket` | US | A | yes | verified |
| SEC registration statements | `securities_registration` | US | A | yes | verified |
| SEC proxy and meeting filings | `shareholder_meeting_material` | US | A | yes | verified |
| Public WARN notice lists | `workforce_advance_notice` | US | A | yes | researched |
| ASX company announcements | `continuous_disclosure` | AU | B | yes | researched |
| GLEIF LEI data | `cross_market_entity_identifier` | Global | B | yes | verified |
| ICO data protection fee register | `data_controller_register` | GB | B | yes | researched |
| Clinical trial registers | `deferred_clinical_trial` | Multiple | B | no | deferred_sector |
| Vehicle and VIN records | `deferred_vehicle_record` | Multiple | B | no | deferred_sector |
| Domain RDAP and zone data | `domain_rdap_dns` | Global | B | no | verified |
| FCC experimental licensing records | `experimental_wireless_filing` | US | B | yes | verified |
| DOL foreign labor disclosure data | `foreign_labor_certification` | US | B | no | researched |
| Public licensing registers | `general_public_licence` | GB local | B | no | candidate |
| Grants.gov opportunities | `grant_opportunity` | US | B | yes | researched |
| Gazette insolvency and strike off notices | `insolvency_preoutcome_notice` | GB | B | yes | researched |
| Internet number resource registries | `internet_number_resources` | Global | B | yes | verified |
| IP Australia trade mark search | `trademark_application` | AU | B | yes | verified |
| NHTSA manufacturer and vehicle information | `vehicle_information` | US | B | yes | verified |
| Companies House charges | `company_charge` | GB | C | no | researched |
| Public court and tribunal dockets | `court_tribunal_docket` | Multiple | C | no | candidate |
| BGP and RPKI activity | `network_telemetry` | Global | C | no | researched |
| USPTO patent application publication | `patent_publication` | US | C | no | researched |
| Personal Property Securities Register | `secured_interest_register` | AU | C | no | researched |
| SEC Form 8-K | `continuous_disclosure` | US | D | no | rejected |
| Customs and shipping manifests | `customs_manifest` | Multiple | D | no | rejected |
| US HSR merger filings | `merger_control_notification` | US | D | no | rejected |
| SEC Form D | `securities_registration` | US | D | no | rejected |
| GitHub, jobs, social and company pages | `voluntary_company_activity` | Global | D | no | rejected |

## How to read the tiers

* Tier A records are the strongest public records for a covered activity.
* Tier B records are useful but have a clear gap, delay, or coverage limit.
* Tier C records are background information and do not drive early alerts.
* Tier D records are rejected as main evidence. Some can still support a lead.

Missing data is not treated as proof unless a source has complete coverage for the exact activity, place and time.
