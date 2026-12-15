# 001 — GTM Lab agent: plan

Status: **approved 2026-12-01; T-02 to T-08, T-12 to T-19 built on main; T-06, T-09, T-10, T-11 changed or dropped by 004 FR-10; T-20 to T-23 open (#68, #69)** · T-19 deployed 2026-12-01 to sa-east-1 for a light demo (Terraform, ADR-0008/0009), running the fake model until Bedrock access is granted · Current state: [handoff](../../handoff.md) · Inputs: [requirements.md](requirements.md), [design.md](design.md), ADRs 0001–0007, [roadmap](../../hoja-de-ruta-gtm-lab.md)

Calendar (C-05): requirements frozen 3 Dec · cloud resources no earlier than 4 Dec (§7) · engine functions stable 7 Dec (A-01) · agent end-to-end 12 Dec · feature freeze 14 Dec · dry run 15–16 Dec · code freeze 17 Dec · event 18–19 Dec.

Slicing: tracer bullet first (T-06 is a thin coach turn through every layer, deployed by 6 Dec), then each task widens one vertical slice. Tasks that touch the UI are done with front 2 (OQ-09). Engine tools are built against the A2 schema with stubs, so the agent never blocks the engine's critical path (C-04).

## Tasks

| ID | Task | Satisfies | Blocked by | Done when | Target |
| --- | --- | --- | --- | --- | --- |
| T-01 | **Spike:** verify design §11 facts (Bedrock Mantle features and pricing, LangGraph interrupt + Postgres checkpointer, chat UI fit, Amplify Next.js + cross-origin SSE, KB size). Update design.md where facts differ. | C-01, C-03, NFR-02, NFR-07 | — | Each §11 item has an answer with a source; design.md and ADRs patched; no live Bedrock call without a stated cost | 3 Dec |
| T-02 | **Service skeleton:** `agent/` Python package (FastAPI, uv), `docker compose` with Postgres, fake LLM, `make test` / `make dev`, CI running tests offline | NFR-11, C-01 | — | `docker compose up` serves `/health`; `make test` green with the network blocked | 3 Dec |
| T-03 | **Agent-owned schema:** migrations for `decision` (INSERT-only trigger), `checkpoint_def`, `submission`, `assessment`, `ruling`, `team_brief`, `audit_event`, `flag`, `llm_call`; RLS on team-scoped tables via `app.team_id` | BR-09, BR-06, NFR-03, NFR-04, NFR-05 | T-02, roadmap A2 | `test_br09_decision_update_rejected`, `test_nfr05_rls_blocks_other_team` green | 4 Dec |
| T-04 | **Auth and context:** JWT verification (shared secret with Next.js), roles `team/mentor/juror/organizer`, `ctx` injected into tools, `team_id` only from the token | FR-01, FR-10, NFR-05, BR-06 | T-02 | HTTP tests: team token can't reach jury routes; body `team_id` is ignored | 4 Dec |
| T-05 | **LLM gateway:** only module that calls Bedrock; model + effort per role; cache breakpoint; refusal handling; `llm_call` row with USD; spend meter and kill switch (USD 25 event / USD 20 dev); per-team message rate limit; fake LLM behind the same interface | NFR-07, NFR-01, NFR-02, ADR-0007 | T-01, T-03 | `test_nfr07_kill_switch_trips_at_cap`, refusal returns fixed Spanish text; one real Haiku call logged with cost | 5 Dec |
| T-06 | **Tracer bullet — coach turn:** `load_context → agent ⇄ tools` with Postgres checkpointer, one tool (`list_checkpoints` reading a seeded def), SSE endpoint, minimal chat page in Next.js; deployed (T-19) | FR-01, NFR-03, NFR-09, C-01 | T-04, T-05 | A seeded team logs in on the deployed URL, asks "¿qué tengo que entregar?", gets a streamed Spanish answer; reload keeps the thread | 6 Dec |
| T-07 | **Decision log:** `log_decision` interrupt → confirm / edit / discard card; corrections insert with `supersedes`; `author` team/agent; manual-form platform router | FR-04, FR-05, FR-19, BR-03, BR-09, ADR-0003 | T-06 | `test_fr05_decision_not_saved_without_confirmation`, `test_fr19_manual_decision_with_agent_disabled` green; card works on a phone | 8 Dec |
| T-08 | **Checkpoints:** `config/checkpoints.yaml` (CP1–CP3 per OQ-01) loaded and versioned without redeploy; `list_checkpoints`; `draft_submission` interrupt; `late` flag; platform submit router | FR-06, FR-16, FR-19, BR-05 | T-06 | Editing a deadline in config shows in team view without redeploy; late submission is flagged; form submit works with the agent off | 8 Dec |
| T-09 | **Knowledge base:** `kb/` content (rules, rubric, frameworks, FAQ) with organizers; in cached prompt if ≤ 30k tokens, else Postgres FTS (design §6); `search_kb` with `kb_id` citations; re-index endpoint | FR-02, FR-17 | T-01, T-06 | A rules question cites a `kb_id`; adding a file + re-index makes it citable | 9 Dec |
| T-10 | **Engine tools:** `get_form`, `get_traction`, `run_survey` wrapping the engine package in-process (stubs on the A2 schema until C4/D2 land); no `run_launch` | FR-03, FR-02, BR-01, BR-07 | T-06, roadmap C4 (9 Dec), D2 (13 Dec) | "¿cuál es mi CAC?" uses the team's real traction sheet; same survey question returns the same result; no launch tool registered | 10 Dec (survey 13 Dec) |
| T-11 | **Coach prompt:** Socratic rules, voseo, `<team_message>` delimiting, untrusted tool text, checkpoint reminder under 30 min | BR-02, BR-03, FR-08, NFR-06, NFR-09, ADR-0005 | T-07, T-08 | Graph test with simulated clock at T-20 min mentions the deadline; prompt versioned | 10 Dec |
| T-12 | **Timeline:** SQL view (decision, launch, survey, submission, ruling); team route (own only) and jury/mentor route (any team) | FR-09, FR-11, NFR-10 | T-07, T-08 | Seeded team shows decisions, 3 launches and checkpoint events in order; readable on a phone | 10 Dec |
| T-13 | **Assessor:** one Sonnet structured-output call per submission, closed enums, untrusted wrapping, `injection_suspected` → `flag` | FR-07, BR-04, BR-08, NFR-06 | T-05, T-08 | Assessment stored separately and never returned on team routes | 11 Dec |
| T-14 | **Rulings:** platform router + jury UI with submission, evidence and assessment side by side; team sees status + comment only | FR-12, BR-04, ADR-0004 | T-12, T-13 | Ruling stored with juror ID and time; team view has no assessment field | 11 Dec |
| T-15 | **Team brief:** deterministic timeline pull → one Sonnet call; citation post-check with one regeneration; cache by `input_hash` | FR-13, NFR-08 | T-12 | Every number/decision sentence has a valid citation; two jurors get the same cached brief | 12 Dec |
| T-16 | **Jury Q&A:** read-only graph scoped to one team, thread `jury:<juror>:<team>`, "no hay registro de eso" when absent | FR-14 | T-12, T-15 | Answer cites log entries; unknown question gets the no-record reply | 12 Dec |
| T-17 | **Organizer controls:** kill-switch toggle (UI falls back to forms), flags + last activity merged into roadmap E4 panel | FR-18, NFR-01, NFR-11, BR-08 | T-08, T-13 | Toggling the switch hides chat within one reload; platform routes keep working | 13 Dec |
| T-18 | **Evals:** fixed sets for Socratic rule, citations, ≥10 injection attempts, voseo; `make eval SUITE=… BUDGET_USD=…`; results in PRs | BR-02, BR-03, FR-13, FR-14, NFR-06, NFR-09 | T-11, T-13, T-15 | All suites pass under a stated budget (≤ USD 3 per full run) | 13 Dec |
| T-19 | **Infra (Terraform + AWS CLI, us-east-1, ADR-0008):** `network`, `data` (+ Budgets 50/80/100), `agent` (ECR, Fargate, internal ALB ≥300 s idle, CloudFront VPC origin), no Redis, `web` (Amplify); task role limited to `bedrock-mantle:CreateInference` on the two models; first deploy carries T-06 | C-03, NFR-01, NFR-07, NFR-11, ADR-0006 | T-01, T-02 | `make infra-init infra-first-deploy` from a clean checkout; Budgets alarm visible; cost quoted to the user before creation | 5–6 Dec |
| T-20 | **Feature freeze check:** `spec-trace` clean; seed data for 6 teams + jurors | C-05 | T-07…T-19 | No uncovered M requirement | 14 Dec |
| T-21 | **Dry run:** 6 teams + 5 jurors; measure p95 first token / tool turn, cost per team, cache hits (`cache_read_input_tokens > 0`), mobile | NFR-02, NFR-07, NFR-10 | T-20 | Numbers recorded in the spec; fix list triaged before 17 Dec | 15–16 Dec |
| T-22 | **Event ops:** runbook (kill switch, plan B forms), scale to 2 tasks on 18 Dec, RDS snapshot 19:30 | NFR-01, NFR-11 | T-21 | Runbook rehearsed once | 17–18 Dec |
| T-23 | **Teardown + retention:** scale to 0, delete ALB, final snapshot, delete RDS; anonymize logs after 30 days | NFR-12, NFR-07, OQ-08 | T-22 | AWS spend stops on 20 Dec; anonymization script tested on a copy | 20 Dec |

## Status on main (2026-12-15)

| Task | State | Evidence |
| --- | --- | --- |
| T-01 to T-05 | Built | `agent/src/gtmlab_agent/llm/`, `auth.py`, migrations 001 to 005, `test_nfr05_*`, `test_nfr07_*` |
| T-06 | Changed | The chat tracer bullet went away with the coach (004 FR-10); the SSE path now serves the jury (`POST /jury/teams/{id}/ask`) |
| T-07, T-08 | Built, forms only | `test_fr05_*`, `test_fr06_*`, `test_fr16_*`, `test_fr19_manual_decision_with_agent_disabled`; the `log_decision` and `draft_submission` interrupts are gone |
| T-09 | Obsolete | No `kb/` and no `search_kb` on main; 004 FR-10 removed the team chatbot that was going to cite it |
| T-10 | Superseded | The engine is a package called by the platform routers (003 FR-17); no team-facing engine tools |
| T-11 | Obsolete | `prompts/coach.md` removed (004 FR-10); `test_004_fr10_coach_removed` |
| T-12 to T-17 | Built | `test_fr09_*`, `test_fr11_*` to `test_fr14_*`, `test_fr18_*`, `test_br08_*` |
| T-18 | Built, reduced | Suites `classifier`, `injection`, `voseo` in `evals/`; `coach-socratic` removed. Running them against Bedrock is #66 |
| T-19 | Built | `infra/*.tf`, deployed 2026-12-01 |
| T-20, T-21 | Open | #68 |
| T-22 | Open | `infra/RUNBOOK-003.md` exists, not rehearsed; #68 |
| T-23 | Open | #69 |

FR-15 (C, cross-team comparison) is not planned. The timeline view supports it if time is left after T-20.

## Critical path

T-01 → T-05 → T-06 (+T-19) → T-07/T-08 → T-11 → T-12 → T-15 → T-20 → T-21. External dependencies: roadmap A2 (schema, 2 Dec) for T-03, C4 (traction, 9 Dec) and D2 (survey, 13 Dec) for T-10. If D2 slips, `run_survey` ships after the dry run or stays out; the coach still reads traction.

## Risks

| Risk | Mitigation |
| --- | --- |
| Engine schema changes after 2 Dec | Tools only touch engine through one adapter module; stubs keep tests green |
| Front 2 has no capacity for agent UI | Chat, cards and jury views are agent-owned routes in the same Next.js app; Uriel builds them |
| Spend overshoot | Gateway meter + kill switch (T-05) before any deploy; evals carry a budget flag |
| SSE cut by CloudFront/ALB timeouts | Comment ping every ≤ 15 s (design §8); fallback is polling the thread state every 1 s |
| Bedrock model access not enabled in time | Request access on 2 Dec (free); fake LLM keeps T-02…T-04 unblocked |

## Traceability

| Requirement | Tasks |
| --- | --- |
| BR-01, BR-07 | T-10 |
| BR-02, BR-03 | T-07, T-11, T-18 |
| BR-04 | T-13, T-14 |
| BR-05 | T-08 |
| BR-06 | T-03, T-04 |
| BR-08 | T-13, T-17 |
| BR-09 | T-03, T-07 |
| BR-10 | Engine (out of this spec) |
| FR-01 | T-04, T-06 |
| FR-02 | T-09, T-10 |
| FR-03 | T-10 |
| FR-04, FR-05 | T-07 |
| FR-06, FR-16 | T-08 |
| FR-07 | T-13 |
| FR-08 | T-11 |
| FR-09, FR-11 | T-12 |
| FR-10 | T-04 |
| FR-12 | T-14 |
| FR-13 | T-15, T-18 |
| FR-14 | T-16, T-18 |
| FR-15 | Not planned (C) |
| FR-17 | T-09 |
| FR-18 | T-17 |
| FR-19 | T-07, T-08 |
| NFR-01 | T-05, T-17, T-19, T-22 |
| NFR-02 | T-05, T-21 |
| NFR-03 | T-03, T-06 |
| NFR-04 | T-03 |
| NFR-05 | T-03, T-04 |
| NFR-06 | T-11, T-13, T-18 |
| NFR-07 | T-05, T-19, T-21, T-23 |
| NFR-08 | T-15 |
| NFR-09 | T-06, T-11, T-18 |
| NFR-10 | T-12, T-21 |
| NFR-11 | T-02, T-17, T-19, T-22 |
| NFR-12 | T-23 |
