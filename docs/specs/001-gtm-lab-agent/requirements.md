# 001 — GTM Lab agent: requirements

Status: **approved 2026-12-01; built on main, with the team coach dropped by [004](../004-strategic-layer/requirements.md) FR-10 (see changelog 2026-12-15)** · Owner: Uriel · Target: ready for the dry run (15–16 Dec 2026), frozen 17 Dec, event 18–19 Dec

## 1. Purpose

A conversational agent on top of the GTM Lab simulator. It serves two audiences:

- **Teams** use it as a Socratic coach and to submit checkpoint tasks during the night.
- **The jury** uses it to see each team's *process*: what they decided, when, why, and on what evidence. They see more than the final pitch.

The agent never decides market outcomes. Purchases, traction and survey data come from the deterministic engine, as set out in `propuesta-gtm-lab.md` § "Riesgos de simular consumidores con IA".

## 2. Actors

| Actor | Description |
| --- | --- |
| Team | 3 students, one shared team code (roadmap E1). **10 teams** (corrected 2026-12-05, see [003](../003-event-dynamic-v2/requirements.md) BR-01). |
| Juror | Picante, Talo, sponsors. They rule on checkpoints, read timelines, query the agent. |
| Mentor | Advisors during the night. Read-only access to timelines (OQ-03). |
| Organizer | Tech Trek staff. They edit checkpoint config and the knowledge base, and monitor teams. |
| Engine | Deterministic simulator (launch, survey, traction sheet). Owned by fronts 1 and 2 of the roadmap. |

## 3. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | The agent never determines who buys, conversion or traction. It only calls engine tools and explains their output. |
| BR-02 | The agent coaches Socratically. It asks questions, cites frameworks and explains data. It does not propose an ICP, price, channel mix or pivot. |
| BR-03 | Any suggestion the agent does make is logged as `author: agent` in the decision log, so the jury can tell team thinking from agent input. |
| BR-04 | Checkpoint completion is ruled by a human juror. The agent's assessment is advisory only. |
| BR-05 | Checkpoints close at fixed times tied to the run-of-show launch closes (22:30, 01:30, 04:30). Late submissions are accepted but flagged late. |
| BR-06 | Each team sees only its own data, conversations and decision log. Teams never see other teams or which niches exist (propuesta § integridad). |
| BR-07 | The same team input to an engine tool yields the same result (deterministic engine plus hash cache for LLM classification). |
| BR-08 | Attempts to manipulate the agent or the jury summary (prompt injection) are logged and visible to organizers. The disqualification rule is published in the event rules. |
| BR-09 | The decision log is append-only. Entries can be superseded by a new entry, never edited or deleted. |
| BR-10 | All money is in USD, at the fixed rate written in the rules (propuesta § moneda). |

## 4. Functional requirements (FR)

### Team-facing

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-01 | M | A team logs in with its team code and gets a chat with the agent, in Spanish. | Given a valid code, the chat opens scoped to that team. An invalid code is rejected. |
| ~~FR-02~~ (dropped 2026-12-15: see changelog) | M | The agent answers questions on rules, frameworks (Mom Test, Bullseye, Disciplined Entrepreneurship, Sean Ellis PMF, LTV/CAC) and the team's own traction data, citing the knowledge base. | Answers on rules cite the KB entry. A question about "my CAC" uses the team's actual traction sheet. |
| ~~FR-03~~ (dropped 2026-12-15: see changelog) | M | The agent can call engine tools on the team's behalf: read form, read launches and traction sheet, run survey. Running a launch stays a UI action the team confirms. | Tool calls appear in the conversation. A launch is never executed without explicit team confirmation. |
| FR-04 | M | When a team makes a decision (ICP chosen, channel change, price change, pivot, drop hypothesis), the agent records it via a `log_decision` tool: decision, alternatives considered, rationale, evidence refs (launch/survey IDs), author (team/agent), timestamp. | After a conversation where the team says "we're switching from Instagram to university events because…", one decision entry exists with those fields filled in. |
| FR-05 | M | The agent asks the team to confirm a decision entry before it's saved, and the team can correct it. | The entry is saved only after confirmation. A correction creates the corrected entry. |
| FR-06 | M | Teams see their checkpoint list (task, deliverables, deadline, status) and submit deliverables via chat or form. | A submission is stored with a timestamp and linked evidence. Status changes to `submitted`. |
| FR-07 | S | On submission, the agent produces a preliminary assessment for the juror: which deliverables are present, gaps, and evidence links, with a rationale. | The assessment is stored separately from the submission and labelled advisory. |
| ~~FR-08~~ (dropped 2026-12-15: see changelog) | S | The agent proactively reminds a team of an upcoming checkpoint deadline when they chat within 30 min of it. | Simulated clock at T-20 min: the next agent reply mentions the deadline. |
| FR-09 | M | Teams can view their own decision timeline. | Timeline view lists entries in order, with author and evidence links. |

### Jury-facing

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-10 | M | A juror logs in with a juror credential and sees all teams. | A juror can open any team. A team credential can't reach jury views. |
| FR-11 | M | Per team, the jury sees a decision timeline merged with engine events (launches, surveys) and checkpoint submissions on one time axis. | The timeline for a seeded team shows decisions, 3 launches and checkpoint events in chronological order. |
| FR-12 | M | The juror rules on each checkpoint submission (approved / needs work / rejected) with an optional comment, seeing the agent's advisory assessment alongside. | The ruling is stored with juror ID and timestamp. The team sees the status, not the agent's assessment (see OQ-04). |
| FR-13 | M | Per team, an agent-generated summary brief for the pitch: problem, ICP evolution, key pivots with rationale, traction, unit economics, open risks. Every claim links to evidence. | Every sentence with a number or decision has a link to a log entry, launch or survey. Generated on demand and cached. |
| FR-14 | S | A juror can ask the agent questions about a team ("why did they pivot at 01:30?"). It answers only from that team's logged data, with citations. | The answer cites log entries. If the data doesn't exist, it says so instead of guessing. |
| FR-15 | C | Cross-team comparison table (checkpoints done, launches, CAC, PMF score). | — |

### Organizer-facing

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-16 | M | Checkpoint definitions (name, deliverables, deadline, rubric hints) live in versioned config that organizers can edit. | Changing a deadline in config shows up in the team and jury views without a redeploy. |
| ~~FR-17~~ (dropped 2026-12-15: see changelog) | M | The organizer knowledge base (rules, rubric, frameworks, FAQ, checkpoint defs) is loaded as files the agent retrieves from. | Adding a markdown file and re-indexing makes it citable. |
| FR-18 | S | Organizer panel: per team, last activity, checkpoint status, flagged injection attempts. | Overlaps roadmap E4. Merge with it rather than duplicating. |
| FR-19 | M | Manual decision-log entry and checkpoint submission via plain form, without the agent (fallback). | With the LLM API key disabled, a team can still submit a checkpoint and a decision entry. |

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Availability | The event runs 20:00–08:00. If the agent or LLM is down, engine, launches, checkpoint submission and manual logging keep working (FR-19). |
| NFR-02 | M | Latency | First token in under 3 s at p95. A tool-using turn completes in under 15 s at p95, with 10 teams and 5 jurors active together. |
| NFR-03 | M | Persistence | Conversations (LangGraph checkpointer), decision log and checkpoints live in one Postgres. Nothing that matters lives only in memory or browser storage. |
| NFR-04 | M | Auditability | Every agent tool call, decision entry, assessment and ruling is stored with actor, timestamp and the inputs that produced it. LLM traces go to LangSmith (or equivalent) for post-event review. |
| NFR-05 | M | Security | Team isolation is enforced server-side on every query (BR-06), not only in the UI. Juror and organizer roles are separate. |
| NFR-06 | M | Injection resistance | Team-supplied text never reaches the jury summary or assessment prompts as instructions. It is delimited as data, and closed-category structured outputs are used where possible. A test set of ≥10 injection attempts must not change an assessment or summary. |
| NFR-07 | M | Cost | **Total AWS spend for this feature (development + dry run + event, infrastructure and Bedrock) stays at or below USD 100.** Enforced by an AWS Budgets alarm at 50/80/100%, an in-app LLM spend meter with an automatic kill switch, and a per-team message rate limit (ADR-0007). |
| NFR-08 | S | Determinism | Engine-tool results are reproducible (BR-07). Summaries are cached once generated, so two jurors see the same brief. |
| NFR-09 | M | Localization | All agent output and UI copy in Rioplatense Spanish (voseo). |
| NFR-10 | M | Mobile | Team chat and jury timeline usable on a phone (roadmap E3 sets the same bar). |
| NFR-11 | S | Operability | One-command local run. Deploy reproducible from the repo. Kill switch to disable the agent without taking the platform down. |
| NFR-12 | M | Privacy | No real personal data in the market or influencers (propuesta). Participant data is deleted or anonymized after the event (OQ-08). |

## 6. Constraints (C)

| ID | Constraint |
| --- | --- |
| C-01 | Python LangGraph service for the agent. Postgres checkpointer. Chat UI inside the Next.js app (open-source if T-01 confirms it fits). |
| C-02 | A single Postgres holds platform, engine and agent data. Convex is dropped (ADR-0002); the roadmap has been updated. |
| C-03 | All infrastructure on AWS, Claude models through Amazon Bedrock (ADR-0006). |
| C-04 | Built by one person (Uriel) as a third track, parallel to engine and platform. Must not block the engine's critical path. |
| C-05 | Dates: requirements frozen 3 Dec, agent end-to-end by 12 Dec, feature freeze 14 Dec, dry run 15–16 Dec, code freeze 17 Dec. |
| C-06 | SDD workflow per `docs/specs/README.md`, using Matt Pocock's skills plus our own in `.claude/skills`. |

## 7. Assumptions (A)

| ID | Assumption |
| --- | --- |
| A-01 | The engine exposes callable functions (launch, survey, traction sheet) with a stable schema by 7 Dec (roadmap A2/C4). The agent wraps them as tools. |
| A-02 | Per-team conversation persistence comes free with the LangGraph checkpointer. No separate cross-session "team profile" memory is built, because the decision log is the memory the agent reads back. |
| A-03 | Each team uses one shared team code, with no per-person identity. Decision authorship is "team", not an individual member. |
| A-04 | Run-of-show times in propuesta are final, or will be final by 5 Dec. |
| A-05 | The jury rubric (propuesta § jurado) is adopted, and "Validación y aprendizaje" is the criterion this agent mainly feeds. |

## 8. Open questions (OQ)

All resolved 2026-12-01. IDs are kept so references stay valid.

| ID | Question | Resolution | Blocks |
| --- | --- | --- | --- |
| OQ-01 | Deliverables per checkpoint? | CP1 (22:30): ICP, beachhead with estimated size, one riskiest hypothesis. CP2 (01:30): survey insights (≥1 behavior question, Mom Test), launch-1 learnings, what changes and why. CP3 (04:30): pivot or persevere rationale citing launches 1–3, final unit economics (CAC, LTV, LTV/CAC). | FR-06, FR-07, FR-16 |
| OQ-02 | Do jurors rule live overnight, or only in the morning? | Rulings open as soon as a submission arrives and must be done by 05:45. Whoever is on duty rules live, and teams see each ruling when it's made. | FR-12 |
| OQ-03 | How many jurors are awake overnight? Do mentors get read access? | At least one juror on duty per launch window. Mentors get a read-only `mentor` role (timeline only, no rulings). | FR-10, roles |
| OQ-04 | Do teams see the agent's assessment? | No. Teams see only the ruling and the juror's comment. | FR-12 |
| OQ-05 | Do checkpoints feed the score? | They are evidence for the "Validación y aprendizaje" criterion, not a separate score. | BR-04, A-05 |
| OQ-06 | LLM budget and model per role? | USD 100 total (NFR-07). Haiku 5.5 by default, Sonnet 5.5 only for low-volume judgment calls (ADR-0007). | NFR-07 |
| OQ-07 | Hosting? | AWS: ECS Fargate, RDS Postgres, Amplify Hosting, Bedrock, all in us-east-1 (ADR-0006). | NFR-01, C-01 |
| OQ-08 | Retention after the event? | Logs kept 30 days for the retro, then anonymized. Sponsors don't get raw access. | NFR-12 |
| OQ-09 | Who owns login and the team form? | The platform (Next.js) owns login, roles and the form. The agent chat and jury views are routes in the same Next.js app, calling the agent service. | FR-01, C-02 |

## 9. Out of scope (W)

- The agent generating survey answers or deciding purchases (BR-01).
- Per-person accounts inside a team.
- Full transcript browsing for jurors (not requested; the timeline and summary replace it).
- Paid "consultora" mechanic (propuesta lists it as "Después").

## 10. Changelog

- 2026-12-01: first draft (grill rounds 1–3). Same day: working answers added for OQ-01–05, 08, 09. Mentor role added under OQ-03.
- 2026-12-01: round 4. All OQs resolved. 12 → 6 teams. AWS + Bedrock (C-03). NFR-07 set to USD 100 total. Status approved.
- 2026-12-05: 6 → 10 teams, actual headcount is 30–40 participants (see [003](../003-event-dynamic-v2/requirements.md) BR-01). NFR-02 updated.
- 2026-12-15: synced with what is on `main` (PR #6, PR #44 and later). Dropped when 004 FR-10 removed the team chatbot: FR-02 (rules and frameworks answers citing the knowledge base), FR-03 (team engine tools through the agent), FR-08 (deadline reminders in chat) and FR-17 (organizer knowledge base). BR-02 and BR-03 now apply to nothing: no agent talks to teams and no code path writes `author: agent`. FR-04 and FR-05 stay only through the manual forms (FR-19); there is no `log_decision` interrupt. FR-01 stays as login only. Still built: FR-06, FR-07, FR-09 to FR-14, FR-16, FR-18, FR-19 (tests `test_fr06_*` to `test_fr19_*` in `agent/tests`). FR-15 was never planned. Plan T-09 (knowledge base) is obsolete, so no reader of KB citations exists. Plan T-20 to T-23 are tracked in #68 (feature freeze, dry run, event ops) and #69 (teardown and retention).
