# Coach turn with a decision confirmation

Spec: [001 design §4.1–4.3](../specs/001-gtm-lab-agent/design.md) · FR-04, FR-05, BR-03, BR-09 · [ADR-0003](../adr/0003-decision-log-is-explicit-and-append-only.md)

**What it shows:** the model can only *propose* a decision. The graph pauses (LangGraph `interrupt`) and nothing is written until the team confirms the card in the UI, so every row in the decision log is something the team stood behind. Memory comes from `load_context` reading the log and the traction data back each turn, not from replaying a long transcript.

![Coach turn with a decision confirmation](img/02-coach-turn-sequence.png)

Source: [`src/02-coach-turn-sequence.html`](src/02-coach-turn-sequence.html)

To stay within five lifelines, "Agent service" folds together FastAPI, the coach graph and the LLM gateway, and "Team" includes the Next.js UI. The gateway still writes an `llm_call` row for every model call (design §7).
