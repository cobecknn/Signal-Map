# GM and Ford report check (3 Oct 2026)

Files checked: the GM and Ford reports Phoenix generated on 3 Oct 08:01 / 08:06 UTC, each as PDF and Word.

## 1. PDF vs Word: same content
- **General Motors:** same text in both. The only differences are layout: words split across lines in the PDF and the table header repeated on each page.
- **Ford:** same text too. The PDF cuts 10 very long rows in the evidence table ("... (continued below the table)") and prints them in full in a "Full text of long entries" section at the end, so the PDF is longer. That is the v8 fix for the "row too high" error. Word shows those rows in full inside the table.
- Section order is the same in all four: disclaimer, Outlook, What to watch for, Analysis, Scoring, Activity over time, All evidence, Links, disclaimer footer.

## 2. Trends and conclusion: present, but with problems

| | General Motors | Ford |
|---|---|---|
| Conclusion (possible project) | Connected-product testing and service preparation, 59/100 | "Possible vehicle activity", 60/100 (vague) |
| Analysis written by | **Qwen** ("Written by a local language model") | **Fixed rules** ("Written from fixed rules"). Qwen did not write it |
| Key records | FCC vehicle radar grant [280], GM CDN certificates [283], NHTSA 2027 listing [284] | FCC grant to **MIT Lincoln Laboratory** [265], NHTSA listing with non-Ford makers [266] |
| Conclusion trustworthy? | Mostly. It is built on real GM records | **No.** Both key records are wrong matches |

### Problems in both reports
1. **The trend line contradicts the table.** The Outlook says "Steady. 1 public change in the latest period (Oct), against a usual 0.0 a month". Activity over time shows GM May 13, Jun 7, Jul 10, Aug 3, Sep 5, and Ford Sep 4. The usual rate should not be 0.0. Scoring also says "Not enough history yet (0 days collected)", even though there are records going back to 1992 (GM) and 1988 (Ford).
2. **Activity over time only shows May to Oct**, so there is no long-run trend even though the evidence goes back decades.
3. **Only the newest 40 evidence items have Qwen descriptions.** GM items 245-284 and Ford items 227-266 do. Everything older has a fixed template ("The SEC lists a 8-K filing by General Motors.").
4. **A missing space before "Record text:"** in every Qwen description (e.g. "on 2026-05-21.Record text: ...").

### Ford only
5. **Wrong-company matches drive the conclusion.** "Lincoln" matched MIT Lincoln Laboratory, so FCC grants to MIT Lincoln Lab show up as Ford evidence (items 262-265). One of them, [265], is a key record. The "ford" substring also pulled Stanford Customs, Ashford Mfg, Affordable Aluminum, Medford Steel, Bradford and Eagle Ford Tanks into the NHTSA key record [266]. These also inflate the Sep trend count.
6. **The analysis fell back to rules** even though Qwen was running: it wrote the 40 descriptions in the same report. The rule text also reads badly: "The public records report that The FCC lists ...", and a bare "Mixed." sentence.
7. **Qwen invented detail.** Ford items 258-260 say the 8-Ks are "listing shareholder meeting materials". The record only says "The SEC lists a 8-K filing".

### GM only
8. Item 272 is a shared certificate that includes huggies-co.com (not GM), and Qwen's description still says it shows "preparation for connected vehicle services". Items 267-272 all repeat that same speculative phrase.
9. GM's Qwen analysis cites only 3 of 284 items. That is OK for key records, but it does not mention the trend at all.

## Suggested fixes (code thread, not applied here)
- Company matching: whole-word / exact manufacturer match for NHTSA makes, and exclude FCC grantees that are not the company (e.g. "MIT Lincoln Laboratory" for Lincoln).
- Trend: compute the usual monthly rate from the dated history already collected, and widen "Activity over time" (e.g. 24 months or by year).
- Find out why the Ford analysis fell back to rules (timeout, or the answer was rejected), and log the reason in the report.
- Add the missing space before "Record text:"; tell Qwen not to add facts that are not in the record.
