# Python LangGraph service and a single Postgres; Convex dropped

The agent is a Python LangGraph service with the Postgres checkpointer. Platform, engine and agent all share one Postgres database, so the jury timeline can join decisions, launches and checkpoints in one query and nothing has to be synced. This replaces roadmap A1's Convex. The front end stays Next.js; where everything runs is ADR-0006.

## Considered Options

- **LangGraph.js inside Next.js + Convex:** one language, but a thinner LangGraph ecosystem, and agent state would live apart from Convex.
- **Plain Claude tool-use loop, no framework:** least code, but we'd hand-build checkpointing, thread persistence and interrupts (needed for confirm-before-save, FR-05).
- **Keep Convex for the platform + Postgres for the agent:** two sources of truth for the timeline.

## Consequences

Fronts 1 and 2 of the roadmap must adopt the Postgres schema on 2 Dec. The engine, being Python (Mesa or pure Python), can be imported by the agent service directly instead of over HTTP.

Also considered: **Claude Managed Agents** (Anthropic hosts the loop). Rejected because the team explicitly chose LangGraph. We also need the engine and the decision log in our own Postgres, in-process.
