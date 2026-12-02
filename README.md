# GTM Lab

Code and documentation for the GTM Lab — a go-to-market simulator built for the Tech Trek x Picante x Talo ideathon (2026-12-19). Teams pick an ICP, run launches across channels, and get traction data back, so judges can evaluate validation and unit economics instead of just the pitch.

- `docs/` — design docs, proposals, and reference material for the simulator
  - [`propuesta-gtm-lab.md`](docs/propuesta-gtm-lab.md) — benchmark against real GTM frameworks (Disciplined Entrepreneurship, Bullseye, The Mom Test), risks of using LLMs to simulate consumers, calibration data, and open questions on scope, run-of-show, and judging
  - [`hoja-de-ruta-gtm-lab.md`](docs/hoja-de-ruta-gtm-lab.md) — build roadmap from Dec 1 to the Dec 18 event: task breakdown with dependencies and done-criteria, go/no-go checkpoints, stretch goals, and stack/scope assumptions (superseded by the ADRs where they differ)
  - [`specs/`](docs/specs/README.md): spec-driven development, with requirements → design → plan per feature
  - [`adr/`](docs/adr/): architecture decision records (the source of truth for stack decisions)
- [`GLOSSARY.md`](GLOSSARY.md): domain terms
- [`CONTRIBUTING.md`](CONTRIBUTING.md): repo rules (commits, branches, testing and eval flows)
- [`agent/`](agent/): the coaching agent service (Python, FastAPI + LangGraph + Postgres). `make up` runs it locally with Docker and a fake LLM; `make test` runs offline
- [`infra/`](infra/README.md): Terraform + AWS CLI scripts for sa-east-1 (ADR-0008, ADR-0009)
- [`evals/`](evals/README.md): on-demand LLM eval suites with a budget
- **Picking up the agent work? Start with [`docs/handoff.md`](docs/handoff.md).**
- Simulator (engine) code: to be added
