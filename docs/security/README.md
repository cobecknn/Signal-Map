# Security notes

**Owner: Ben (slice 7), threat notes from Week 7.**

- Secrets: `.env` files are gitignored; no credentials in code, commits, or fixtures. Fixtures in `tests/fixtures/` are redacted where needed.
- What a compromised API key exposes, per source, goes here (A2 material).
- Collectors only read public records. They never scan or probe company systems.
