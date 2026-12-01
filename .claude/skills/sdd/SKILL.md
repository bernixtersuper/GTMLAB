---
name: sdd
description: Spec-driven development flow for GTM Lab. Use when starting a new feature, changing scope, or moving a spec in docs/specs/ to its next stage (requirements, design, plan, tickets, implementation).
---

# Spec-driven development (GTM Lab)

Specs live in `docs/specs/NNN-short-name/`. Read `docs/specs/README.md` for conventions. A stage starts only after the previous one is approved by the user.

## Stages

1. **Grill.** Call the Skill tool with `grill-with-docs`. Resolve the decisions that requirements depend on. Glossary terms and ADRs get written as they settle.
2. **requirements.md.** Business rules (BR), functional (FR, MoSCoW plus acceptance criteria), non-functional (NFR, measurable), constraints (C), assumptions (A), open questions (OQ), out of scope. Approved when no OQ is marked as blocking and every FR has acceptance criteria.
3. **design.md.** Architecture, data model, interfaces and tool contracts, prompts, UI flows, and test seams (call `codebase-design` for vocabulary; agree seams with the user, as `tdd` requires). Every section lists the IDs it satisfies. Hard-to-reverse choices become ADRs, not prose buried in the design.
4. **plan.md.** Tasks `T-NN` with: satisfies (IDs), blocked by, done-when, target date. Slice tasks vertically (tracer bullets). Respect the event calendar in `docs/hoja-de-ruta-gtm-lab.md`.
5. **Tickets.** Call `to-tickets` with plan.md. Each issue carries `Spec:` and `Satisfies:` lines (see `docs/agents/issue-tracker.md`). Creating issues is outward-facing, so confirm with the user first.
6. **Build.** `implement-spec` or one ticket at a time with `tdd`. Test names start with the FR they verify (`test_fr04_...`).
7. **Close the stage.** Run `spec-trace`, fix the gaps it finds, update the status in `docs/specs/README.md`.

## Rules

- Never renumber IDs. To drop one: `~~FR-12~~ (dropped YYYY-MM-DD: reason)`.
- When a later stage reveals a requirement is wrong, edit requirements.md first (and note it in its changelog), then continue downstream.
- When a spec contradicts `docs/propuesta-gtm-lab.md` or `docs/hoja-de-ruta-gtm-lab.md`, say so explicitly and record the reason (ADR if it qualifies).
- A default the user hasn't confirmed is marked `(default, confirm)` in the spec until they do.
