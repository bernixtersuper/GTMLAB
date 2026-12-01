# Data model (agent-owned tables)

Spec: [001 design §3](../specs/001-gtm-lab-agent/design.md) · FR-04, FR-06, FR-11, FR-12, BR-09, NFR-04, NFR-07

**What it shows:** how a checkpoint ruling and every decision link back to the evidence the jury checks (launches, surveys). It also shows that the **timeline** the jury reads is a view over these tables, not a copy, so it can't drift from the data. Platform and engine tables (`team`, `launch`, `survey`) are owned by roadmap A2 and appear here only as link targets.

```mermaid
erDiagram
  team ||--o{ decision : "logs (append-only)"
  decision |o--o| decision : "supersedes"
  decision }o--o{ launch : "evidence"
  decision }o--o{ survey : "evidence"

  checkpoint_def ||--o{ submission : "versioned def"
  team ||--o{ submission : "submits"
  submission ||--o{ assessment : "advisory (agent)"
  submission ||--o{ ruling : "binding (juror)"

  team ||--o{ launch : "max 3"
  team ||--o{ survey : "runs"

  decision {
    uuid id PK
    uuid team_id FK
    text kind "icp|channel|price|pivot|hypothesis_dropped|other"
    text summary
    text_arr alternatives
    text rationale
    jsonb evidence "launch / survey / traction ids"
    text author "team|agent"
    text source "chat|manual_form"
    uuid supersedes FK
    timestamptz created_at
  }
  checkpoint_def {
    text id PK
    int version
    timestamptz due_at
    jsonb deliverables
  }
  submission {
    uuid id PK
    uuid team_id FK
    text checkpoint_id FK
    bool late
    jsonb deliverables
    jsonb evidence
  }
  assessment {
    uuid id PK
    uuid submission_id FK
    jsonb coverage "present|partial|missing"
    bool injection_suspected
    text prompt_version
  }
  ruling {
    uuid id PK
    uuid submission_id FK
    text juror_id
    text verdict "approved|needs_work|rejected"
    text comment
  }
```

`timeline` (SQL view) = `UNION ALL` of `decision`, `launch`, `survey`, `submission` and `ruling`, ordered by time and filtered by `team_id`. Left out on purpose: bookkeeping tables that hang off `team` and don't link to evidence: `llm_call` (spend meter), `audit_event`, `flag`, `team_brief`. See design §3.
