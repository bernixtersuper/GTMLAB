# 001 — GTM Lab agent: design

Status: **approved 2026-12-01** · Diagrams: [docs/diagrams](../../diagrams/README.md) · Inputs: [requirements.md](requirements.md), ADRs 0001–0007, [GLOSSARY.md](../../../GLOSSARY.md)

Library APIs named here (LangGraph, the `anthropic` SDK's Bedrock client) must be checked against the versions we pin, in spike T-01, before code depends on them. My knowledge of them can lag behind current releases.

## 1. Architecture

```
            Browser (phone or laptop)
   team chat · decision timeline · checkpoints · jury views
                        │
   Next.js app (Amplify Hosting), owned with platform front 2  ← FR-01, FR-10, OQ-09
   - login: team code / juror / mentor / organizer
   - sends the code to POST /auth/login, keeps the returned JWT {role, team_id?}
   - UI only: never touches Postgres or Bedrock
                        │ HTTPS + SSE (JWT) via CloudFront → internal ALB (§8)
   Agent service (Python, FastAPI + LangGraph, ECS Fargate)  ← C-01, ADR-0002/0006
   ├─ coach graph   (one thread per team)
   ├─ jury graph    (brief + Q&A, read-only tools)
   ├─ assessor      (single structured call per submission)
   ├─ engine package (imported in-process, deterministic)   ← ADR-0001
   └─ LLM gateway → Bedrock (Haiku 5.5 / Sonnet 5.5)         ← ADR-0006/0007
                        │
   RDS Postgres (single DB)                                 ← C-02, NFR-03
   platform tables · engine tables · agent tables · LangGraph checkpointer
```

**Why one Next.js app plus one Python service:** the platform team already planned Next.js. The Python service is the **only** component that can reach Postgres (RDS stays private inside the VPC, and Amplify's server-side compute runs outside it). It is also the only one that calls Bedrock. The engine is imported as a library, so no extra network hop sits on the hot path.

The service has two kinds of routes: the **agent** routes (LangGraph, LLM) and the **platform** routes (forms, launches, decisions, submissions, rulings; no LLM). If Bedrock fails or the kill switch is on, only the agent routes are affected (NFR-01, FR-19); see §4.4 and [diagram 01](../../diagrams/01-system-aws.md). The service runs as 2 Fargate tasks on event night, so one crashing task doesn't take the platform down.

## 2. Roles and isolation (BR-06, NFR-05, FR-10)

| Role | Sees | Can do |
| --- | --- | --- |
| `team` | Only its own `team_id` rows | Chat, confirm decisions, submit checkpoints, launch (via UI) |
| `mentor` | All timelines (read) | Nothing else |
| `juror` | All teams, briefs, assessments | Rule on submissions, query the jury agent |
| `organizer` | Everything | Edit checkpoint config, re-index the knowledge base, kill switch |

- The agent service checks the code (`team` or `staff` table) and signs the JWT (HS256, 14 h, secret ≥ 32 bytes), because Next.js has no database access (§1). Next.js only stores and forwards it. It is verified on every request. `team_id` is taken from the token, never from the request body or model output. (Changed 2026-12-01 in T-04; this was "Next.js signs the JWT".)
- Every tool function receives a `ctx` with `role` and `team_id`, injected by the graph runtime and not visible to the model. Every SQL query filters on `ctx.team_id` for the team role.
- Postgres row-level security on team-scoped tables is the second line of defense: the service sets `app.team_id` per transaction.

## 3. Data model (FR-04, FR-06, FR-11, FR-12, BR-09, NFR-04)

Only the agent-owned tables are listed. Platform and engine tables (`team`, `form`, `launch`, `traction_sheet`, `survey`) are owned by roadmap A2 and referenced by ID.

```sql
decision (                        -- append-only (BR-09): INSERT only, enforced by a trigger
  id uuid pk, team_id fk, created_at timestamptz,
  kind text check (kind in ('icp','channel','price','pivot','hypothesis_dropped','other')),
  summary text, alternatives text[], rationale text,
  evidence jsonb,                 -- [{type:'launch'|'survey'|'traction', id}]
  author text check (author in ('team','agent')),   -- BR-03
  source text check (source in ('chat','manual_form')), -- FR-19
  supersedes uuid null fk decision,
  thread_id text null, message_id text null,         -- jump back to the conversation
  tool_call_id text null,          -- unique (thread_id, tool_call_id): a resumed interrupt re-runs its node, so the insert must be idempotent (T-01)
)

checkpoint_def (                  -- loaded from config/checkpoints.yaml, versioned (FR-16)
  id text pk, version int, title_es text, opens_at, due_at,
  deliverables jsonb,             -- [{key, label_es, required, rubric_hint}]
  launch_no int null
)

submission (
  id uuid pk, team_id, checkpoint_id, checkpoint_version, submitted_at,
  late bool,                      -- BR-05
  deliverables jsonb, evidence jsonb, source text
)

assessment (                      -- advisory, never shown to teams (OQ-04)
  id, submission_id, created_at, model, prompt_version,
  coverage jsonb,                 -- per deliverable: present|partial|missing + evidence ids
  gaps text[], rationale text, injection_suspected bool
)

ruling ( id, submission_id, juror_id, created_at,
  verdict text check (verdict in ('approved','needs_work','rejected')), comment text )

team_brief ( team_id, generated_at, input_hash, body_md, citations jsonb )   -- cached (NFR-08)

audit_event (                     -- every tool call and agent write (NFR-04)
  id, at, actor_role, actor_id, team_id, kind, tool, input jsonb, output_ref, trace_id )

flag ( id, team_id, at, kind, excerpt, reviewed_by )   -- injection attempts (BR-08, FR-18)

staff ( id, role, code, name )    -- juror/mentor/organizer codes; provisional until E1 decides staff login
app_flag ( key, value, updated_at, updated_by )         -- agent_enabled kill switch (§4.4)

llm_call (                        -- spend meter (NFR-07, ADR-0007)
  id, at, role text,              -- coach|assessor|brief|jury_qa|eval
  team_id null, model, input_tokens, cache_read_tokens, cache_write_tokens,
  output_tokens, usd numeric(10,6), stop_reason, trace_id )
```

**Timeline (FR-11)** is a SQL view (`security_invoker`, so RLS applies; built with decision, submission and ruling, engine rows join when A2 lands): `UNION ALL` of `decision`, `launch`, `survey`, `submission` and `ruling`, ordered by timestamp. It's one query because everything is in one database (ADR-0002).

## 4. Coach graph (team-facing)

### 4.1 Shape

```
START → load_context → agent ⇄ tools → (confirm_decision interrupt) → agent → END
```

- **Thread:** one LangGraph thread per team (`thread_id = team:<id>`), persisted by the Postgres checkpointer (NFR-03, A-02).
- **load_context** (deterministic node, no LLM): reads the team's form, latest traction summary, open checkpoints with time left, and the last N decisions. It builds a compact context block, which gives the model memory through data instead of transcript length.
- **agent:** Claude with tools. System prompt = role and Socratic rules (BR-02) + knowledge base excerpt + output language rules (NFR-09).
- **Nodes are ours, not prebuilt** (T-01): the `agent ⇄ tools` loop is ~60 lines calling the LLM gateway, because LangGraph's prebuilt tool nodes expect LangChain messages. `ctx` reaches tools through LangGraph's `context=` runtime parameter, never the message list. Tokens stream with `stream_mode=["custom","updates"]` (the `messages` mode sees nothing from a direct SDK call). Pins: `langgraph==1.2.25`, `langgraph-checkpoint-postgres==3.2.1` (`AsyncPostgresSaver`, psycopg pool with `autocommit=True, prepare_threshold=0`, explicit `setup()`). Fallback if the loop drags: `langchain-aws` `ChatAnthropicMantle`.
- **confirm_decision:** `log_decision` doesn't write. It raises a LangGraph `interrupt` carrying the draft entry. The UI renders a confirmation card (confirm / edit / discard), and the resumed value is what gets inserted (FR-05, ADR-0003).

### 4.2 Tools

| Tool | Satisfies | Behavior |
| --- | --- | --- |
| `get_form()` | FR-03 | The team's current form |
| `get_traction(launch_no?)` | FR-02, FR-03 | Traction sheet for one or all launches |
| `run_survey(question, interest)` | FR-03 | Calls the engine. Deterministic by (team, question) hash (BR-07). The per-launch cap is enforced in the engine |
| `search_kb(query)` | FR-02, FR-17 | Returns knowledge-base chunks with `kb_id`. The agent must cite `kb_id` for rule answers |
| `list_checkpoints()` | FR-06 | Defs + this team's status |
| `draft_submission(checkpoint_id, deliverables)` | FR-06 | Same interrupt pattern as decisions: the team confirms before it's stored |
| `log_decision(kind, summary, alternatives, rationale, evidence, author)` | FR-04, FR-05, BR-03 | Interrupt, then insert |

**No `run_launch` tool.** Launches spend one of three scarce attempts, so they stay a UI action (FR-03). The agent can explain a launch config, but not fire one.

### 4.3 Prompting rules (coach)

- Socratic (ADR-0005). If the team asks "what ICP should we pick?", the agent asks back about their evidence, points to the framework, and offers to log the decision once they make it. If the agent does state a concrete option, it must call `log_decision(author='agent')` or say explicitly that it's only an example. The eval set (§9) checks this.
- Team text is wrapped as data (`<team_message>…</team_message>`). Form and survey text inside tool results is marked untrusted (NFR-06).
- Per-turn context and checkpoint reminders (FR-08): `load_context` writes a compact facts block (time, checkpoints with minutes left and status) that the gateway sends as a **second system block after the cache breakpoint**, so it changes every turn without breaking the cached prefix. When a checkpoint is pending and due in ≤ 30 min, the block adds a `RECORDATORIO` line asking the model to mention it. (Built 2026-12-01; no mid-conversation system message needed, so T-01's open check on that is moot.)

### 4.3b HTTP contract (built 2026-12-01)

| Route | Role | Notes |
| --- | --- | --- |
| `POST /auth/login {code}` | — | Team or staff code → JWT (§2) |
| `POST /coach/chat {message}` or `{resume}` | team | SSE events: `token` (text), `tool_start`/`tool_end` `{name, ok}`, `interrupt` `{id, value:{type: confirm_decision\|confirm_submission, tool_call_id, draft}}`, `error` `{code, message}`, `done`. 503 when the kill switch is off, 429 over the per-team rate (6/min). FastAPI sends a `: ping` comment every 15 s |
| `GET /coach/thread` | team | History plus pending confirmation cards, so a reload rebuilds the UI |
| `POST /decisions`, `GET /decisions` | team | Manual form (FR-19); always `author=team`, `source=manual_form` |
| `GET /checkpoints`, `POST /submissions`, `GET /timeline` | team | Status per checkpoint; late flag; own timeline |
| `GET /jury/teams`, `GET /jury/teams/{id}/timeline` | juror, mentor, organizer | |
| `GET /jury/teams/{id}/submissions`, `POST /jury/submissions/{id}/ruling` | juror, organizer | Assessment shown here only (OQ-04) |
| `GET/POST /organizer/agent`, `POST /organizer/checkpoints/reload`, `GET /organizer/teams`, `GET /organizer/flags`, `POST /organizer/flags/{id}/review` | organizer | Kill switch, config reload (FR-16), panel (FR-18) |

Confirm tools (`log_decision`, `draft_submission`) never write. The `tools` node runs the other tools; a `confirm` node raises one `interrupt` per draft, validated with `response_schema` (`{action: confirm|edit|discard, draft?}`), and writes after it, idempotent on `(thread_id, tool_call_id)`.

### 4.4 Fallback path (FR-19, NFR-01, NFR-11)

- The Next.js forms for decision, submission and launch call the service's **platform routers**: same Python package, separate FastAPI routers from the agent graph, no LLM, never blocked by the kill switch. `AGENT_ENABLED=0` boots the service with only those routers (and is what roadmap E5, plan B, runs locally).
- Kill switch: `agent_enabled` flag in the database. When off, the UI hides chat and shows forms. Organizers toggle it.

## 5. Jury side

### 5.1 Assessor (FR-07, BR-04, NFR-06)

This is a single call, not an agent loop. Input: checkpoint def + submission + referenced evidence rows, each wrapped as untrusted data. Output uses **structured outputs** (`output_config.format` JSON schema with closed enums for coverage status), not forced tool use, because forced `tool_choice` returns a 400 on Sonnet 5.5. Also stored: `injection_suspected`. If true, a `flag` row is written. The assessment is never shown to teams (OQ-04).

### 5.2 Team brief (FR-13, NFR-08)

A deterministic SQL pull of the timeline goes into one generation call. Each claim must cite `[d:<decision_id>]`, `[l:<launch_no>]`, `[s:<survey_id>]` or `[c:<submission_id>]`. A post-check rejects the brief and regenerates once if it has a number or decision sentence without a citation, or cites an ID not in the input. The brief is cached by `input_hash` (hash of timeline rows), so every juror sees the same one until data changes.

### 5.3 Jury Q&A (FR-14)

A small graph with read-only tools scoped to one `team_id`: `get_timeline`, `get_decision`, `get_traction`, `get_submission`. The prompt rule is to answer only from tool output and cite, and to say "no hay registro de eso" otherwise. Thread `jury:<juror_id>:<team_id>`.

### 5.4 Ruling UI (FR-12)

Submission, evidence links and assessment side by side, with three buttons and a comment field. The ruling goes through a platform router; no LLM is involved.

## 6. Knowledge base (FR-17)

- `kb/` folder in the repo: markdown files (rules, rubric, frameworks, FAQ). `config/checkpoints.yaml` is rendered into the knowledge base too.
- Indexing: chunk by heading, Postgres full-text search (Spanish config). Embeddings aren't needed at this size, and FTS keeps everything in one database. Re-indexing is an organizer endpoint.
- If the whole knowledge base stays under ~30k tokens, put it all in the cached system prompt and drop `search_kb`. Decide in T-01 once the content exists.

## 7. Models, caching and cost (OQ-06, NFR-02, NFR-07, ADR-0007)

All calls go through one **LLM gateway** module. It is the only code that touches Bedrock: it picks the model per role, sets effort, adds cache breakpoints, handles refusals, writes an `llm_call` row with the computed USD, and refuses calls when the kill switch is on.

| Role | Model (Bedrock ID) | Effort | Volume (6 teams) |
| --- | --- | --- | --- |
| Coach | `anthropic.claude-haiku-5-5` | `low` (Haiku defaults to `medium`, so set it explicitly) | ~1,100 calls |
| Jury Q&A | `anthropic.claude-haiku-5-5` | `low` | ~50 calls |
| Assessor | `anthropic.claude-sonnet-5-5` | `medium` | ~18 calls |
| Team brief | `anthropic.claude-sonnet-5-5` | `medium` | ~20 calls |

- **Caching:** stable prefix = tools (fixed order) + system prompt + knowledge base, with a cache breakpoint at its end. Per-team context comes after it. No timestamps in the prefix. The dry run checks `cache_read_input_tokens > 0`.
- **Refusals:** Bedrock has no server-side fallback. The gateway checks `stop_reason` first; on `refusal` it returns a fixed Spanish message and logs it.
- **Sampling:** no `temperature`, `top_p` or `top_k` (rejected under API version `2026-10-21`).

### Cost budget (cap: USD 100 total, NFR-07)

LLM prices are Bedrock list prices for us-east-1, checked 2026-12-01 with the AWS Pricing API. Global profile: Haiku 5.5 is 0.10 in / 0.50 out / 0.01 cache read; Sonnet 5.5 is 2 / 10 / 0.10, all per million tokens. The mantle endpoint most likely bills the **regional** rate (+10%): Haiku 0.11 / 0.55 / 0.1375 cache write (5 min) / 0.011 cache read; Sonnet 2.2 / 11 / 2.75 / 0.11. The gateway meter uses the regional rates. Confirm on the first dev bill's usage type. Haiku 5.5 charges 5× for the **whole request** above 100k input tokens, so the gateway rejects prompts over 90k tokens.

| Item | Assumption | USD |
| --- | --- | --- |
| Coach (Haiku) | 1,100 calls × (3k uncached + 17k cached in, 1.5k out) + cache writes | ~2 |
| Assessor + briefs (Sonnet) | 18 × (10k in, 2k out) + 20 × (20k in, 3k out) | ~2 |
| Jury Q&A (Haiku) | | <1 |
| **Event LLM** | | **~5** |
| Development, evals, dry run (LLM) | Hard cap via meter | 15 |
| Fargate | 0.5 vCPU / 1 GB, ~16 days, +1 task on event night | ~10 |
| ALB | ~16 days | ~10 |
| Public IPv4 | 1–2 addresses (Fargate tasks; ALB is internal behind CloudFront) | ~3 |
| CloudFront | free tier covers event traffic | ~0 |
| RDS `db.t4g.micro` + 20 GB gp3 | ~16 days | ~8 |
| Amplify Hosting | builds + SSR | ~4 |
| Secrets Manager, CloudWatch, ECR | | ~4 |
| Final snapshot (30-day retention) | | ~2 |
| **Total** | | **~61** |

That leaves about USD 39 of buffer. The guards:

- An AWS Budgets alarm at USD 50 / 80 / 100.
- The gateway's kill switch trips when the event-night LLM meter passes USD 25 or the dev/eval meter passes USD 20.
- Cloud resources are created **no earlier than 4 Dec**. Development before that runs locally (`docker compose`), and calls Bedrock only from the dev account with the meter on.

## 8. Deployment (OQ-07, NFR-01, NFR-11, ADR-0006)

- **Region:** sa-east-1 for everything; Claude through `bedrock-runtime` with `global.` inference profiles (ADR-0009, supersedes us-east-1 and mantle).
- **IaC:** Terraform in `infra/` plus AWS CLI scripts (ADR-0008, replaces CDK). Files: `network` (VPC; public subnets for Fargate with no NAT, private subnets for the ALB and RDS, which CloudFront VPC origins require), `data` (RDS, Secrets Manager), `agent` (ECR, Fargate service, **internal** ALB with idle timeout ≥ 300 s), `edge` (CloudFront distribution with a VPC origin), `budget` (50/80/100, filtered by tag `project=gtmlab` because the account is shared). `web` (Amplify) comes with the Next.js app. No Redis.
- **HTTPS without a domain (T-01):** an HTTPS Amplify page can't call an `http://` ALB (mixed content), and ACM can't issue for `*.elb.amazonaws.com`. CloudFront's default `*.cloudfront.net` certificate fronts an internal ALB through a VPC origin: caching off, forward `Authorization` and `Origin`, allow `OPTIONS`/`POST`. This also removes the ALB's public IPs. CORS is handled in FastAPI. The browser uses a fetch-based stream (not `EventSource`, which can't send `Authorization`), and the server sends an SSE comment ping every ≤ 15 s so neither CloudFront's origin timeout nor the ALB cuts it. uvicorn keep-alive > ALB idle timeout.
- **Agent service:** one Fargate task with ALB health checks; scaled to 2 tasks on 18 Dec. Shared state lives only in Postgres, so tasks are stateless (T-01 resumed one thread from a second graph instance). The IAM task role can only call `bedrock-mantle:CreateInference` on `arn:aws:bedrock-mantle:us-east-1:<acct>:project/*`, conditioned on `bedrock-mantle:Model` ∈ {Haiku 5.5, Sonnet 5.5}, and read its secrets. `AWS_BEARER_TOKEN_BEDROCK` must stay unset, because it overrides the role.
- **Postgres:** RDS single-AZ, point-in-time recovery on, manual snapshot at 19:30 on 18 Dec. Not publicly accessible; the Fargate security group is the only ingress.
- **Next.js:** Amplify Hosting, connected to the GitHub repo; preview branches off. Classic Amplify Hosting supports SSR for Next.js 12–15 only, without streaming; the new Amplify needs Next.js ≥ 15.5.15 and caps functions at 60 s. Either way the chat stream goes **browser → CloudFront → agent service directly**, never through a Next.js route. Runtime env vars are written to `.env.production` at build time on classic.
- **Observability:** CloudWatch logs + `audit_event` + `llm_call`. LangSmith is optional and stays off unless free.
- **Local:** `docker compose up` runs Postgres, the agent service (with Bedrock or a fake LLM) and Next.js dev.
- **After the event:** scale Fargate to 0, delete the ALB, take a final RDS snapshot and delete the instance (OQ-08). Restore only if the retro needs it.

## 9. Testing seams (NFR-06, NFR-08, per the `tdd` skill)

| Seam | What it catches | What it misses |
| --- | --- | --- |
| **Tool functions** (pure Python, fake database) | Isolation (BR-06), append-only (BR-09), late flag (BR-05), determinism (BR-07) | Model behavior |
| **Graph with a scripted fake model** | Interrupt/confirm flow (FR-05), kill switch, reminder injection (FR-08), no launch tool (FR-03) | Prompt quality |
| **HTTP API** (agent service + test Postgres) | Auth/roles (FR-10, NFR-05), RLS, SSE contract with UI | UI |
| **LLM evals** (real model, small fixed set, run on demand) | Socratic rule (BR-02/03), citations (FR-13/14), ≥10 injection cases (NFR-06), Spanish voseo (NFR-09) | Live load |
| **Dry run** (15–16 Dec) | Latency p95 (NFR-02), cost per team (NFR-07), mobile (NFR-10) | — |

Test names start with the FR or NFR they verify (`test_fr05_decision_not_saved_without_confirmation`).

## 10. Traceability

| Requirement | Design section |
| --- | --- |
| BR-01, BR-07 | §1, §4.2 (engine as tools, no launch tool), ADR-0001 |
| BR-02, BR-03 | §4.3, §9 evals, ADR-0005 |
| BR-04 | §5.1, §5.4, ADR-0004 |
| BR-05 | §3 `submission.late` |
| BR-06 | §2 |
| BR-08 | §3 `flag`, §5.1 |
| BR-09 | §3 trigger, ADR-0003 |
| BR-10 | Engine (out of this spec); displayed values come from it unchanged |
| FR-01, FR-10 | §1, §2 |
| FR-02, FR-17 | §4.2 `search_kb`, §6 |
| FR-03 | §4.2 |
| FR-04, FR-05 | §3 `decision`, §4.1 interrupt |
| FR-06, FR-16 | §3 `checkpoint_def`, `submission`, §4.2 |
| FR-07 | §5.1 |
| FR-08 | §4.3 |
| FR-09, FR-11 | §3 timeline view |
| FR-12 | §5.4 |
| FR-13 | §5.2 |
| FR-14 | §5.3 |
| FR-15 | Not designed (C); timeline view supports it later |
| FR-18 | §3 `flag`, `audit_event`; UI merges with roadmap E4 |
| FR-19 | §4.4 |
| NFR-01, NFR-11 | §4.4, §8 |
| NFR-02, NFR-07 | §3 `llm_call`, §7, §8, §9 dry run |
| NFR-03 | §1, §3 |
| NFR-04 | §3 `audit_event`, §8 |
| NFR-05 | §2 |
| NFR-06 | §4.3, §5.1, §9 |
| NFR-08 | §5.2 |
| NFR-09 | §4.3, §9 |
| NFR-10 | UI (platform), §9 dry run |
| NFR-12 | OQ-08 working answer; retention job in plan |

## 11. Spike T-01 (by 3 Dec): facts to verify before building

1. **Bedrock access:** Haiku 5.5 and Sonnet 5.5 enabled in the account. The `bedrock-mantle` endpoint in us-east-1 accepts `AnthropicBedrockMantle` with `output_config.effort`, structured outputs, `cache_control`, and mid-conversation system messages. Measure time to first token and per-call cost against the §7 assumptions.
2. **LangGraph:** the current `interrupt`/resume API and the Postgres checkpointer package. Expose the graph through our own FastAPI + SSE (default), or through the LangGraph server API? That decides whether LangChain's Agent Chat UI or assistant-ui works as-is. Fallback: a custom chat component in Next.js.
3. **Amplify:** Amplify Hosting supports the Next.js version front 2 picks, and SSE from the browser to the ALB works across origins (CORS).
4. **Knowledge-base size:** put it all in the cached prompt (≤30k tokens) or use Postgres full-text search.

### Results (2026-12-01, docs + local runs; no Bedrock call made yet)

| # | Answer | Changed |
| --- | --- | --- |
| 1 | `anthropic[bedrock]>=2.11,<3` (`AsyncAnthropicBedrockMantle`, SigV4 via the task role). IDs `anthropic.claude-haiku-5-5` / `anthropic.claude-sonnet-5-5`, no `us.` prefix. Effort, structured outputs, `cache_control` (≥ 512 tokens, max 4 breakpoints) and mid-conversation system messages are documented on mantle. Forced `tool_choice` and prefill are rejected on both models. **Still open:** model access must be enabled in the account, and one live call (< USD 0.01) confirms the system-message and TTFT behavior. | §7 pricing, §8 IAM |
| 2 | Own FastAPI + SSE. LangGraph Server needs an Enterprise license and Redis to self-host; Agent Chat UI is archived; assistant-ui's LangGraph runtime only talks to LangGraph Server. The chat and confirmation card are a custom Next.js component (assistant-ui `LocalRuntime` optional). | §3 `tool_call_id`, §4.1 |
| 3 | Chat streams browser → CloudFront → internal ALB; never through Amplify compute. Front 2 picks classic Amplify (Next.js ≤ 15) or the new Amplify (≥ 15.5.15). | §1, §8 |
| 4 | Open until `kb/` content exists (T-09). | — |

AWS now recommends `bedrock-runtime` (also serves the Messages API) for new apps. The gateway keeps the endpoint a config value, so switching doesn't touch callers.
