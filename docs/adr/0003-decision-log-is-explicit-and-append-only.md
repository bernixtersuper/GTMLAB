# The decision log is explicit, team-confirmed and append-only

Decisions are written by a `log_decision` tool call that the team confirms (a LangGraph interrupt), into an append-only table. They are never inferred later from transcripts. The jury needs a record the team stands behind, and "show the whole process" means corrections must stay visible instead of overwriting history. Satisfies FR-04, FR-05, BR-09.

## Considered Options

- **Summarize transcripts after the fact:** cheaper to build, but the record isn't attributable, can hallucinate decisions, and is open to injection from team text.
- **Editable records:** simpler UX, but erases the pivot history the jury wants to see.
