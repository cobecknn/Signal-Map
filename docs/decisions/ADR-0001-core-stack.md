# ADR-0001: Core stack
**Date:** 2026-08-18 | **Author:** Andrew | **Status:** proposed

## Context
Seven people are building separate parts in ten weeks. The stack must be familiar, easy to test, and reliable for the final demo.

## Options considered
1. **Python for everything**: Simple to test, but less suitable for the planned timeline interface.
2. **TypeScript for everything**: Good for the interface, but the team is more comfortable testing the data work in Python.
3. **Next.js and Python FastAPI**: Chosen because each part uses a language the team already knows. It does require a clear contract between the web app and API.

## Decision
- Frontend: React + TypeScript (Next.js)
- Backend: Python FastAPI
- Filter & scoring modules: pure, dependency-free Python packages
- Database: Postgres
- Scheduling: cron-style scheduled jobs, not a streaming platform
- Optional report-writing service behind a testable interface
- Hosting: a simple public service such as Vercel, Railway, or Fly
- Tests: GitHub Actions on every proposed change

## Rationale
The team chose familiar tools that can run in small scheduled jobs. The main rules stay in plain Python so they can be tested without a server. A database keeps company profiles, observations, signals, and timelines together.

## Consequences
Tests and scheduled demos should be easier. The web app and API still need a clear shared format. Real-time alerts are outside the prototype.

## Revisit if
Use the Python-only option if running both parts puts the Week 6 demo at risk.
