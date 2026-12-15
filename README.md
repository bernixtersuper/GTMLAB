# GTM Lab

Code and documentation for the GTM Lab — a go-to-market simulator built for Tech Trek Picanthon (2026-12-19). Teams pick an ICP, run launches across channels, and get traction data back, so judges can evaluate validation and unit economics instead of just the pitch.

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 20.9 or newer. Python 3.13 is installed by uv. Nothing local touches AWS: the agent uses a fake LLM, so it costs nothing.

```bash
make setup        # once: Python and Node dependencies
make dev          # terminal 1: Postgres in Docker + agent API on :8000 (migrations run on start)
make web          # terminal 2: team app on http://localhost:3000
make seed seed-demo   # once, with the API running: team codes and a demo team with data
```

Log in at http://localhost:3000 with a team code:

| Code | What you get |
| --- | --- |
| `DEMO01` | "Pilates Ya": 2 launches, a resolved case, hypotheses, a retro and a workspace. Best for a first look. |
| `EQ1A2B` … `EQ6L7M` | Empty teams (`seed_dev.sql`). Use these to try flows without touching the demo team. |

The staff codes (`JUR001`, `MEN001`, `ORG001`) work against the API, but the jury and organizer screens aren't built yet.

Good to know:

- Data persists in the `db-data` Docker volume. The decision log, cash ledger and form versions are append-only, so to start over run `docker compose down -v` (this deletes all local data), then `make dev` and `make seed seed-demo` again.
- `make up` runs the API inside Docker instead of `make dev`. Both use port 8000, so run one or the other.
- To review the night before 18 Dec, start the API with a fake event clock: `make dev CLOCK=2026-12-18T22:05:00-03:00`. The clock runs forward from there, and each auto-reload resets it to that time. The night's schedule is in `config/schedule.yaml` until an organizer saves one.
- Stop `make web` before re-running `make setup`. Reinstalling `node_modules` under a running dev server leaves it serving 500s until you restart it.
- `make test` and `make lint` check the API. For the web app: `cd web && npx tsc --noEmit && npm run lint`.

## What's here

- `docs/` — design docs, proposals, and reference material for the simulator
  - [`propuesta-gtm-lab.md`](docs/propuesta-gtm-lab.md) — benchmark against real GTM frameworks (Disciplined Entrepreneurship, Bullseye, The Mom Test), risks of using LLMs to simulate consumers, calibration data, and open questions on scope, run-of-show, and judging
  - [`hoja-de-ruta-gtm-lab.md`](docs/hoja-de-ruta-gtm-lab.md) — build roadmap from Dec 1 to the Dec 18 event: task breakdown with dependencies and done-criteria, go/no-go checkpoints, stretch goals, and stack/scope assumptions (superseded by the ADRs where they differ)
  - [`specs/`](docs/specs/README.md): spec-driven development, with requirements → design → plan per feature
  - [`adr/`](docs/adr/): architecture decision records (the source of truth for stack decisions)
- [`GLOSSARY.md`](GLOSSARY.md): domain terms
- [`CONTRIBUTING.md`](CONTRIBUTING.md): repo rules (commits, branches, testing and eval flows)
- [`docs/COLLABORATING.md`](docs/COLLABORATING.md): quickstart for picking up or reviewing a GitHub issue
- [`agent/`](agent/): the coaching agent service (Python, FastAPI + LangGraph + Postgres). `make up` runs it locally with Docker and a fake LLM; `make test` runs offline
- [`web/`](web/README.md): the team app (Next.js + shadcn/ui), talking to the agent API
- [`infra/`](infra/README.md): Terraform + AWS CLI scripts for sa-east-1 (ADR-0008, ADR-0009)
- [`evals/`](evals/README.md): on-demand LLM eval suites with a budget
- **Picking up the agent work? Start with [`docs/handoff.md`](docs/handoff.md).**
- Simulator (engine) code: to be added
