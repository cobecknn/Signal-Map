# noise-filter - slice 2 (Abdullahi)

The v2 rules flag wildcard certificates, email and marketing infrastructure, known CDN hosts and vendor certificate common names. They do not yet identify renewals or generic repeated certificates.

Input `RawObservation` → output `FilteredSignal` (see `docs/contracts/`). Decisions retain the observation ID, reasons and filter version.

Live discovery adapts saved CT public events to this contract before ranking or baseline calculations. A certificate with multiple DNS names is excluded only when every name matches a noise rule. Unknown names remain eligible; certificate issuers are not treated as common names. Other public source families are unaffected.

The original evidence stays in SQLite. Investigations expose excluded records in the full timeline with their reasons, and separate routine CT records, additional same-source records and older history in the review counts. Cached presentation snapshots remain curated fixtures.

Run the labelled 200-record evaluation from the repository root:

```bash
.venv/bin/python packages/noise-filter/scripts/evaluate_filter.py packages/noise-filter/tests/fixtures/labelled_ct_200.json
```

The evaluation reports precision, recall and the individual mistakes. The labelled corpus is a baseline for improving the rules, not proof that every retained certificate is meaningful.
