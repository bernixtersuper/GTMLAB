# Coach turn with a decision confirmation

Spec: [001 design §4.1–4.3](../specs/001-gtm-lab-agent/design.md) · FR-04, FR-05, BR-03, BR-09 · [ADR-0003](../adr/0003-decision-log-is-explicit-and-append-only.md)

**What it shows:** the model can only *propose* a decision. The graph pauses (LangGraph `interrupt`) and nothing is written until the team confirms the card in the UI, so every row in the decision log is something the team stood behind. Memory comes from `load_context` reading the log and the traction data back each turn, not from replaying a long transcript.

```mermaid
sequenceDiagram
  autonumber
  actor T as Team (browser)
  participant UI as Next.js (Amplify)
  participant API as FastAPI
  participant G as Coach graph
  participant DB as Postgres
  participant GW as LLM gateway
  participant B as Bedrock (Haiku 5.5)

  T->>UI: "Pasamos de Instagram a eventos en la facu porque…"
  UI->>API: POST /chat (JWT team:7), opens SSE
  API->>G: run thread "team:7"
  G->>DB: load_context: form, traction, open checkpoints, last decisions
  G->>GW: messages + tools (cached prefix: tools, system, knowledge base)
  GW->>B: InvokeModel (effort low)
  B-->>GW: tool_use log_decision(kind=channel, rationale, evidence=[l:1])
  GW->>DB: INSERT llm_call (tokens, USD)
  G->>DB: checkpoint state (paused)
  G-->>UI: interrupt: draft decision card
  UI-->>T: "¿Registramos esta decisión?" confirm / edit / discard

  alt team confirms (or edits)
    T->>UI: confirm
    UI->>API: POST /chat/resume {value: confirmed draft}
    API->>G: resume thread
    G->>DB: INSERT decision (author=team, source=chat), append-only
    G->>DB: INSERT audit_event
    G->>GW: continue turn
    GW->>B: InvokeModel
    B-->>GW: Socratic follow-up question
    G-->>UI: stream reply (SSE)
  else team discards
    T->>UI: discard
    UI->>API: resume {value: null}
    G-->>UI: reply without logging (nothing written)
  end
```
