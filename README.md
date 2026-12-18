# GTM Lab

Code and documentation for the GTM Lab — a go-to-market simulator built for Tech Trek, Picanthon y Talo (18–19 Dec 2026). Teams pick an ICP, run launches across channels, and get traction data back, so judges can evaluate validation and unit economics instead of just the pitch.

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 20.9 or newer. Python 3.13 is installed by uv. Nothing local touches AWS: the agent uses a fake LLM, so it costs nothing.

```bash
make setup        # once: Python and Node dependencies
make dev          # terminal 1: Postgres in Docker + agent API on :8000 (migrations run on start)
make web          # terminal 2: team app on http://localhost:3000
make seed seed-demo   # once, with the API running: team codes and a demo team with data
```

Log in at http://localhost:3000 with a code. Teams land on the hub; staff land on their own screens.

| Code | What you get |
| --- | --- |
| `DEMO01` | "Pilates Ya": 2 launches, a resolved case, hypotheses, a retro and a workspace. Most steps of the path show as done. Best for a first look. |
| `EQ1A2B`, `EQ2C3D`, `EQ3E4F`, `EQ4G5H`, `EQ5J6K`, `EQ6L7M`, `EQ7N8P`, `EQ8Q9R`, `EQ9S2T`, `EQ0U3V` | The ten empty teams ("Equipo 1" to "Equipo 10", `agent/scripts/seed_dev.sql`). Pick a vertical, see the onboarding, then a hub where only Reglas is open. Use these to try flows without touching the demo team. |
| `JUR001`, `JUR002` | Jurors. Land on `/jurado`: team list, timelines, briefs, the advisory AI assessment of case resolutions, rulings and the rubric. They rule; the AI only suggests. |
| `MEN001` | Mentor. Lands on the staff screens with a read-only view of the teams (market tools, alliances, night diary), can send messages and browse the Galería. Has no ruling power. |
| `ORG001` | Organizer. The full staff panel: unlock journey steps for a team, open or close the Galería, send live messages to teams, publish night events, register alliances, and manage the schedule and the agent. |

What a team sees, in order:

- **Onboarding** (first visit): 3 to 4 short screens on the path, the optional missions, that the jury decides, and what to figure out. Re-open it from the hub.
- **Hub** (`/equipo`): one tile per step and a row of optional missions (Social, Alianzas, Logros, Decisiones).
- **Rules gate**: Lab stays locked until the team presses "Ya leí las reglas". Later steps unlock as the team saves its work. Steps repeat for each of the three launches ("Ronda n/3").
- **Agenda**: the header countdown opens the night's schedule for the team's vertical.
- **Galería**: closed while the teams play. When the organizer opens it, a tile appears in the hub where teams publish their pitch and react to others with SVG stickers. Jurors, mentors and the organizer can browse it any time.
- **Live staff messages**: an organizer message shows as a toast on the team's screen and stays in its messages.

Good to know:

- Data persists in the `db-data` Docker volume. The decision log, cash ledger and form versions are append-only, so to start over run `docker compose down -v` (this deletes all local data), then `make dev` and `make seed seed-demo` again.
- `make up` runs the API inside Docker instead of `make dev`. Both use port 8000, so run one or the other.
- To review the night before 18 Dec, start the API with a fake event clock: `make dev CLOCK=2026-12-18T22:05:00-03:00`. The clock runs forward from there, and each auto-reload resets it to that time. The night's schedule is in `config/schedule.yaml` until an organizer saves one.
- Stop `make web` before re-running `make setup`. Reinstalling `node_modules` under a running dev server leaves it serving 500s until you restart it.
- `make dry-run` plays one compressed event night offline (10 teams, jurors, staff, three launch windows, Galería, tie-break) against its own database and API port 8199, then prints the final table, p95 per endpoint and every failed check. It leaves the dev stack on :8000 alone. See the dry run section of [`infra/RUNBOOK-003.md`](infra/RUNBOOK-003.md).
- `make test` and `make lint` check the API. For the web app: `cd web && npx tsc --noEmit && npm run lint`.

## What's here

- `docs/` — design docs, proposals, and reference material for the simulator
  - [`propuesta-gtm-lab.md`](docs/propuesta-gtm-lab.md) — benchmark against real GTM frameworks (Disciplined Entrepreneurship, Bullseye, The Mom Test), risks of using LLMs to simulate consumers, calibration data, and open questions on scope, run-of-show, and judging
  - [`hoja-de-ruta-gtm-lab.md`](docs/hoja-de-ruta-gtm-lab.md) — build roadmap from Dec 1 to the Dec 18 event: task breakdown with dependencies and done-criteria, go/no-go checkpoints, stretch goals, and stack/scope assumptions (superseded by the ADRs where they differ)
  - [`specs/`](docs/specs/README.md): spec-driven development, with requirements → design → plan per feature
  - [`adr/`](docs/adr/): architecture decision records (the source of truth for stack decisions)
- [`GLOSSARY.md`](GLOSSARY.md): domain terms
- [`CONTRIBUTING.md`](CONTRIBUTING.md): repo rules (commits, branches, testing and eval flows)
- [`agent/`](agent/): the coaching agent service (Python, FastAPI + LangGraph + Postgres). `make up` runs it locally with Docker and a fake LLM; `make test` runs offline
- [`web/`](web/README.md): the team app (Next.js + shadcn/ui), talking to the agent API
- [`infra/`](infra/README.md): Terraform + AWS CLI scripts for sa-east-1 (ADR-0008, ADR-0009)
- [`evals/`](evals/README.md): on-demand LLM eval suites with a budget
- **Picking up the agent work? Start with [`docs/handoff.md`](docs/handoff.md).**
