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

| # | Feature | Status (checked against `main` on 2026-12-15) |
| --- | --- | --- |
| 001 | [GTM Lab agent](001-gtm-lab-agent/requirements.md) | requirements, [design](001-gtm-lab-agent/design.md) and [plan](001-gtm-lab-agent/plan.md): approved 2026-12-01. Built: login, decision log, checkpoints, timeline, assessor, rulings, brief, jury Q&A, organizer panel, evals, infra. Dropped by 004 FR-10: the team coach (FR-02, FR-03, FR-08, FR-17; T-06 chat, T-09, T-10 coach tools, T-11). Open: T-20 and T-21 in #68, T-22 and T-23 in #68 and #69. |
| 002 | [Startup cases and team workspace](002-startup-cases-and-workspace/requirements.md) | requirements: approved 2026-12-02, rev 3 built. [design](002-startup-cases-and-workspace/design.md): approved, built (PR #3, PR #44). Open: FR-09, FR-10 (table only), FR-14, FR-16, FR-17 what-if, FR-25, FR-07 LLM wording, FR-19 brief citations of cases and form versions. |
| 003 | [Event dynamic v2](003-event-dynamic-v2/requirements.md) | requirements: approved 2026-12-11. [design](003-event-dynamic-v2/design.md): approved, built (PR #44, PR #67 launch windows). [plan](003-event-dynamic-v2/plan.md): approved; every task merged except T-41 (#42, UI/UX pass) and T-50 (#43, deploy), then the dry run in #68. |
| 004 | [Strategic layer: verticals, achievements, roles](004-strategic-layer/requirements.md) | requirements: approved 2026-12-08, built (PR #6, merged 2026-12-11; PR #46 vertical names). [design](004-strategic-layer/design.md): approved, built. Open: none of the FRs; the Logros redesign is #77. |

Dropped or deferred items are recorded with a date in the changelog of the spec that owns them.
