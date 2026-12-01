# Data model (agent-owned tables)

Spec: [001 design §3](../specs/001-gtm-lab-agent/design.md) · FR-04, FR-06, FR-11, FR-12, BR-09, NFR-04, NFR-07

**What it shows:** how a checkpoint ruling and every decision link back to the evidence the jury checks (launches, surveys). It also shows that the **timeline** the jury reads is a view over these tables, not a copy, so it can't drift from the data. Dashed grey entities (`team`, `launch`, `survey`) are owned by the platform and engine (roadmap A2) and appear here only as link targets. `decision.supersedes` points to an earlier decision; corrections are new rows, never edits.

![Decisions, checkpoints and their evidence](img/03-data-model.png)

Source: [`src/03-data-model.html`](src/03-data-model.html)

`timeline` (SQL view) = `UNION ALL` of `decision`, `launch`, `survey`, `submission` and `ruling`, ordered by time and filtered by `team_id`. Left out on purpose: bookkeeping tables that hang off `team` and don't link to evidence: `llm_call` (spend meter), `audit_event`, `flag`, `team_brief`. See design §3.
