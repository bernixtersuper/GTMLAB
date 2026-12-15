# Specs (spec-driven development)

Each feature lives in `docs/specs/NNN-short-name/` and moves through three files, in order. A file isn't started until the one before it is approved.

| File | Answers | Contains | Approved when |
| --- | --- | --- | --- |
| `requirements.md` | What and why | Business rules (BR), functional (FR) and non-functional (NFR) requirements, constraints (C), assumptions (A), open questions (OQ), acceptance criteria | No blocking OQ left; every FR has acceptance criteria |
| `design.md` | How | Architecture, data model, LangGraph graph, tool contracts, prompts, UI flows, decision records (ADR) | Every FR/NFR maps to a design element |
| `plan.md` | In what order | Tasks with IDs, dependencies, done-criteria, dates, mapped to requirement IDs | Every task traces to ≥1 requirement |

## Conventions

- **IDs are permanent.** Never renumber. A dropped requirement is marked `~~FR-12~~ (dropped: reason)`.
- **Traceability:** design sections and plan tasks cite the requirement IDs they satisfy. Tests name the FR they verify (`test_fr07_*`).
- **Priority (MoSCoW):** `M` must, `S` should, `C` could, `W` won't (this time).
- **Language:** specs, code and IDs in English. Product copy (agent, UI) in Rioplatense Spanish.
- **Source docs:** [`../propuesta-gtm-lab.md`](../propuesta-gtm-lab.md) and [`../hoja-de-ruta-gtm-lab.md`](../hoja-de-ruta-gtm-lab.md) are inputs. When a spec contradicts them, the spec records the decision and why.

## Index

| # | Feature | Status |
| --- | --- | --- |
| 001 | [GTM Lab agent](001-gtm-lab-agent/requirements.md) | requirements: approved · [design](001-gtm-lab-agent/design.md): approved (T-01 facts folded in) · [plan](001-gtm-lab-agent/plan.md): approved |
| 002 | [Startup cases and team workspace](002-startup-cases-and-workspace/requirements.md) | requirements: approved, rev 2 (redesign, schedule, staff messages) under review · [design](002-startup-cases-and-workspace/design.md): draft with rev 2 §9 |
| 003 | [Event dynamic v2](003-event-dynamic-v2/requirements.md) | requirements: approved 2026-12-11 · [design](003-event-dynamic-v2/design.md): approved to build · [plan](003-event-dynamic-v2/plan.md): approved |
| 004 | [Strategic layer: verticals, achievements, roles](004-strategic-layer/requirements.md) | requirements: draft, approved to build 2026-12-08 · [design](004-strategic-layer/design.md): draft |
