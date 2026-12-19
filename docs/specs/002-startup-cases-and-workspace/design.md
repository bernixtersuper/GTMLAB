# 002 — Startup cases and team workspace: design

Status: **approved, built (rev 2 §9 and rev 3 §9.5b on main, PR #3, PR #44)** · Requirements: [requirements.md](requirements.md) (approved)

Same service, database and auth as [001 design](../001-gtm-lab-agent/design.md). New code goes into the Python service as **platform routers** (no LLM, never blocked by the kill switch, 001 §4.4), plus a new Next.js app in `web/`.

## 1. Architecture (C-01, NFR-05)

```
web/ (Next.js, shadcn/ui themed)  ──fetch + Bearer──▶  agent service (FastAPI)
  team tabs · jury · organizer                          ├─ 001 routers (auth, coach, decisions, checkpoints, jury, organizer)
                                                        └─ 002 platform routers: /cases, /form, /cash, /hypotheses,
                                                           /retros, /workspace, /launches, /organizer/cases
                                                                   │
                                                              Postgres (RLS per team)
```

- The browser talks to the service directly (001 handoff: CloudFront URL, `fetch` streaming for SSE). Locally: `http://localhost:8000`, web on `:3000`.
- The token lives in `sessionStorage` (cleared on tab close, NFR-03 says nothing important lives in the browser: this is only the session).
- **Engine boundary (BR-01, A-01, A-05).** The engine doesn't exist in this repo yet. Launches are read from a provisional `launch` table with the same role as 001's provisional `team` table: A2 replaces it. The scripted test team (FR-28) writes launches there. The service never computes traction.

## 2. Data model (BR-03, BR-04, BR-09, BR-10, BR-11)

Migration `006_cases_workspace.sql`. Every team table gets the 001 RLS policies (read: staff or own team; insert: own team or staff). Tables marked *append-only* use the 001 `forbid_change` trigger.

| Table | Purpose | Notes |
| --- | --- | --- |
| `form_version` *append-only* | FR-08, BR-04 | `(team_id, version)` pk; `fields jsonb` (name, problem, value_prop, icp, price_usd, card_fee_pct, zones[], channels[]); `case_instance_id`, `decision_id` nullable; `created_by`. The current form is the max version. |
| `launch` *provisional (A2)* | FR-11, FR-17 | `(team_id, launch_no)` pk; `form_version`, `budget_usd`, `ran_at`, `traction jsonb` (reach, buyers, conversion, cac, revenue_usd, by_zone[], by_channel[], reasons[], feedback[]). |
| `case_def` | FR-01, FR-03 | `(id, version)` pk; loaded from `config/cases.yaml` (source `library`) or inserted live (source `live`, `published_by`, `targets text[]` or null = all). |
| `case_instance` | FR-02, FR-04, FR-05 | One per (team, case): `fired_at`, `due_at`, `wave` (launch no. or null), `trigger_values jsonb` (why it fired, FR-21), `shown_at` (null = queued). Unique `(team_id, case_id)`, so re-evaluation fires nothing new (BR-02). |
| `case_resolution` *append-only* | FR-06, FR-08 | `instance_id`, diagnosis, evidence jsonb, options jsonb `[{label, pros, cons}]`, `chosen`, rationale, `form_changes jsonb`, `late`, `form_version` (if created), `decision_id`. A newer row for the same instance supersedes the older one. |
| `case_ruling` | FR-10 | Like 001 `ruling`, per resolution. |
| `cash_entry` *append-only* | FR-26, BR-11 | `amount_usd numeric(12,2)` (+/−), `category` (initial, launch, influencer, interviews, expansion, revenue, other), `reason`, `ref`. Balance = sum. A deduction that would make the balance negative is refused inside the same transaction, which takes a per-team advisory lock. |
| `hypothesis` + `hypothesis_status` *append-only* | FR-22 | Status rows carry `status`, `evidence`, `decision_id`. |
| `retro` *append-only* | FR-23 | Per launch; latest row wins. |
| `workspace_version` *append-only* | FR-18 | `fields jsonb` (name, tagline, description, landing_url); `deck_path`. Files go to `GTMLAB_UPLOAD_DIR` locally and to S3 in the cloud (same interface). |

`decision.kind` gains `case`, `expansion`, `hypothesis`; `evidence.type` gains `case`, `interview`, `form`. Timeline view adds `case_fired`, `case_resolved`, `form_version`, `launch`, `retro`, `cash`.

## 3. Cases (FR-01–FR-07, FR-24, BR-01, BR-02)

### 3.1 Template (config/cases.yaml)

```yaml
- id: zona-fria
  title_es: "Vendés en una zona y en otra no"
  category: mercado            # mercado | precio | finanzas | expansion | regulacion | canales | producto | inversores
  required: true
  due: next_launch_close       # or {hours: 2} or an ISO time
  trigger: {type: zone_conversion_gap, min_overall_pct: 1.0, max_zone_ratio: 0.5}
  narrative_es: "En {zone_low} convertiste {zone_low_conv}% y en {zone_high} {zone_high_conv}%..."
  questions: [{key: diagnosis, label_es: "..."}]
  form_fields: [zones, channels, price_usd, icp]
  rubric_hints: ["..."]
```

### 3.2 Triggers: a pure function

`evaluate(defs, snapshot, now) -> list[Fired]` in `cases/triggers.py`. `snapshot` = current form, previous forms, launches, resolutions, cash balance. Each trigger type is a small pure function returning `None` or the values that met it. Supported types: `at` (time), `after_launch {n}`, `zone_conversion_gap`, `fee_share {min_pct}`, `zone_added {zone?}`, `resolution_chosen {case, option, after_launch?}` (FR-24), `cash_below {usd}`, `all` (AND of several). Narrative placeholders are filled only from these values (FR-07: every number comes from data).

### 3.3 When evaluation runs, and the cadence (FR-04)

Evaluation runs on reads of `GET /cases` and after writes that change the snapshot (launch recorded, resolution, form version). The unique `(team_id, case_id)` makes it idempotent. New instances in one evaluation form a **wave**. Inside a wave: required first, then optional, ordered by template order; at most 1 required + 2 optional get `shown_at`; the rest wait queued. A queued case is shown as soon as the team has fewer than 3 open. Live cases (source `live`) are always shown immediately.

### 3.4 Resolution flow (FR-06, FR-08, BR-03, BR-04)

One transaction: insert `case_resolution`; insert a `decision` (`kind='case'`, alternatives = option labels, evidence includes `{type:'case', id}`); if `form_changes` is non-empty, insert `form_version` N+1 = current fields merged with the changes, linked to the case and decision; if zones were added, charge `expansion` cash per new zone (USD 500, config). Re-evaluate triggers afterwards.

The agent tool `resolve_case` (later ticket) drafts the same payload and uses the 001 confirm-interrupt pattern.

## 4. HTTP contract (002 platform routers)

| Route | Role | Requirement |
| --- | --- | --- |
| `GET /cases` | team | Evaluates triggers, returns shown cases with status (open, resolved, expired, late) and narrative filled in. FR-02, FR-04, FR-05 |
| `GET /cases/{instance}` · `POST /cases/{instance}/resolution` | team | FR-06, FR-08 |
| `GET /form` · `GET /form/versions` · `POST /form` | team | Current form, history, plain edit (creates a version, decision optional). FR-08 |
| `GET /launches` | team | Launch list with traction (provisional table). FR-11, FR-17 |
| `GET /cash` | team | Balance, ledger, spend by category, runway. FR-26 |
| `GET/POST /hypotheses` · `POST /hypotheses/{id}/status` | team | FR-22 |
| `GET/POST /retros` | team | FR-23 |
| `GET/POST /workspace` · `POST /workspace/deck` | team | FR-18 |
| `GET /organizer/cases` · `POST /organizer/cases` (publish live) · `POST /organizer/cases/reload` | organizer, juror (publish) | FR-01, FR-03, FR-21 |
| `GET /jury/teams/{id}/cases|forms|workspace|cash` | juror, mentor, organizer | FR-20 |
| `GET /jury/case-resolutions/{id}/assessment` | juror, organizer | Advisory AI reading of a resolution, or `null`. Table `case_assessment` (migration 028): append-only, no team policy, so a team token reads zero rows. The agent writes it after `POST /cases/{instance}/resolution` returns, with the `assessor` role (Sonnet) and prompt `case_assessor`. Same rules as 001 FR-07: untrusted team text in `<team_resolution>`, schema-checked output with one retry, injection flag, silent skip when the agent is off. FR-09 |

## 5. Web app (FR-15, FR-16, NFR-01, NFR-02)

> Superseded by §9.5 (rev 2): layout and theme changed. Data fetching and the API client below still apply.

- Next.js (App Router, TypeScript), Tailwind v4, shadcn/ui components copied into `web/components/ui` and restyled. All data fetching is client-side through `lib/api.ts` (bearer token); no Next.js server talks to the database.
- Layout: left rail with the tabs on ≥ 1024 px; on phones, a top bar with the current tab and a sheet menu. The header always shows team name, cash balance and the next deadline.
- Routes: `/` login · `/equipo/{agente,casos,producto,mercado,canales,metricas,caja,decisiones,demo,entregas,resumen}` · `/jurado` · `/organizacion` (later tickets).

### 5.1 Theme (NFR-01)

| Token | Value | Use |
| --- | --- | --- |
| `--background` | `#F7F5F0` | Page (warm paper) |
| `--surface` | `#FFFFFF` | Cards |
| `--foreground` | `#22211E` | Text |
| `--muted-foreground` | `#5E5C56` | Secondary text (AA on both backgrounds) |
| `--border` | `#E4E0D6` | Hairlines |
| `--accent` | `#B4532F` | One accent: primary buttons, active tab, links |
| `--success` / `--warning` / `--danger` | `#2F6B47` / `#8A5A00` / `#A12F2F` | Status only |
| Radius | 10 px cards, 8 px inputs and buttons, full for pills | |
| Type | Body: IBM Plex Sans 16 px / 1.6. Headings: Source Serif 4. Numbers: tabular figures. Minimum 14 px. | |

No shadows beyond a 1 px border, no gradients, no blur, no animated entrances. Transitions only on colour and background, 120 ms. Dark mode is out of scope for the event (the venue is lit, phones vary): one theme, done well.

## 6. Test seams

- `cases/triggers.py` pure function: unit tests per trigger type and for wave capping (BR-02, FR-04).
- HTTP API seam against the real Postgres, as in 001: resolution → decision + form version + cash (FR-06, FR-08, FR-26), RLS isolation (BR-09), insufficient cash refused.
- Test names: `test_002_fr04_*`, so they don't collide with 001's IDs.
- Web: type-check and lint in CI; manual check on 375 px and desktop for each tab (NFR-02).

## 7. Out of this pass (later tickets)

Profile interviews (FR-13), influencers (FR-14) and buyer feedback (FR-25) need personas and engine reason codes (A-01). The web tabs show these as not available yet. Advisory assessment (FR-09), jury and organizer screens (FR-20, FR-21) and the agent's `resolve_case` tool come after the team app.

## 8. Traceability

| Requirement | Design |
| --- | --- |
| BR-01, BR-02, FR-02, FR-04, FR-07, FR-24 | §3.2, §3.3 |
| BR-03, BR-04, FR-06, FR-08 | §2, §3.4 |
| BR-09, NFR-05 (001) | §2 RLS |
| BR-10, BR-11, FR-26 | §2 `cash_entry` |
| FR-01, FR-03, FR-21 | §3.1, §4 |
| FR-11, FR-17 | §1 engine boundary, §2 `launch` |
| FR-15, FR-16, NFR-01, NFR-02 | §5 |
| FR-18, FR-22, FR-23, FR-28 | §2, §4 |
| FR-14 | §10 |
| FR-09, FR-10, FR-13, FR-20, FR-25, FR-27 | §7 (later) |
| FR-15 (rev 2), NFR-01 (rev 2) | §9.5 |
| FR-29, BR-13 | §9.3 |
| FR-30, FR-31, BR-12, NFR-07 | §9.1 |
| FR-32, BR-14 | §9.2 |
| FR-33 | §9.4 |

## 9. Rev 2 (2026-12-02): redesign, schedule and staff messages

Satisfies FR-15 (rev 2), FR-29–FR-33, BR-12–BR-14, NFR-01 (rev 2), NFR-07. Supersedes §5 layout and §5.1 theme.

### 9.1 Event schedule (FR-30, FR-31, BR-12)

- Table `schedule_version` *append-only*: `version` pk, `items jsonb`, `created_by`, `created_at`. The current schedule is the max version. History is the table (FR-30 "every change is kept").
- Item: `{id, kind, title_es, starts_at, ends_at?, checkpoint_id?, launch_no?}`. `kind` ∈ `stage | checkpoint | launch_close | event | pitch`. `id` is stable across versions, so a move can be detected.
- If the table is empty, the service serves version 0 built from `config/schedule.yaml`, the propuesta run of show (OQ-11 default). The first organizer save writes version 1.
- **Deadlines follow the schedule:**
  - Checkpoint deadlines are read from the schedule item with that `checkpoint_id`, and fall back to `checkpoint_def.due_at`. This applies to the team list and to the `late` flag on submission.
  - `next_launch_close` case deadlines use the schedule's `launch_close` items. `Game.launch_closes` stays only as the YAML fallback.
  - When a save moves a `launch_close` item, the same transaction moves `case_instance.due_at` from the old time to the new one, for open cases only. Resolved cases keep their `late` flag.
- `GET /schedule` (any signed-in role) returns `{version, items, now}`. `now` is the server clock, so countdowns don't drift on teams' phones. `POST /organizer/schedule` (organizer) takes the full item list and validates it: ordered times, known kinds, at most one item per `checkpoint_id` and `launch_no`. `GET /organizer/schedule/history` lists the versions.
- Teams poll `GET /schedule` with the 10 s shell poll (NFR-07).

### 9.2 Staff messages (FR-32, BR-14, OQ-13)

- Table `staff_message` *append-only*: `id`, `body` (≤ 280 chars), `level` (`info | urgent`), `targets text[]` (null = all teams), `link` (a tab path or `case:<instance>`), `sent_by`, `sent_by_role`, `created_at`. Withdrawal is a separate append-only row in `staff_message_withdrawal (message_id, by, at)`.
- `POST /staff/messages` (organizer, mentor, juror). `GET /messages` (team: messages for all or for the team, not withdrawn, newest first; staff: all). `POST /organizer/messages/{id}/withdraw` (organizer).
- Team RLS: a team reads rows where `targets is null or team_id = any(targets)`. Teams can't insert.
- UI: an unseen urgent message is shown as a banner under the event bar until dismissed. Info messages show as a toast and in the messages panel. "Seen" is kept in the browser only (`localStorage`), since it's not evidence.

### 9.3 Lab progression (FR-29, BR-13, OQ-12)

Computed in the browser from `GET /form`, `GET /launches` and `GET /cases`. There's nothing to store, and no score:
- **Slots:** name, problem, ICP, value proposition, price (price plus pricing model), channels, zones. A slot is filled when its field is non-empty.
- **Unlocks (default, confirm):** channels and zones after problem, ICP and value proposition. Mercado charts after launch 1. Pitch is always open.
- Progress = filled slots ÷ 7, shown as the team's own blueprint. Nothing is compared between teams.

### 9.4 Cases as incidents (FR-33, FR-07)

- Each template gains `sender {name_es, role_es}` and `exhibit` (`zone_conversion | channel_cac | unit_margin | cash_runway | none`). The exhibit is drawn in the browser from the team's own launches, form and cash. No new numbers are invented (FR-07).
- The resolution is 4 steps on the client: Diagnose (questions + diagnosis + evidence) → Options (≥ 2, pros and cons) → Decide (choice, rationale, product changes) → Impact (field diff + cash charge preview, then confirm). There's one `POST /cases/{id}/resolution` at the end, unchanged.

### 9.4b Wording pass (FR-07)

- `cases/wording.py` rewrites a filled narrative (`service.fill`) with Haiku (gateway role `case_wording`, prompt `case_wording.md`). Off by default (`GTMLAB_CASE_WORDING_LLM=1` turns it on). The model only changes tone: the engine's numbers, zones and outcomes are never inputs it can alter (ADR-0001).
- Guard: the rewrite is accepted only if its set of numbers equals the original's (verbatim, same separators), every string value from the trigger (zone and channel names) is still in it, it has no `{}` or tags, and it is at most 1.5x as long. Otherwise, and on kill switch, spend cap, refusal, timeout (8 s) or any backend error, the reader gets the deterministic narrative.
- Cache: table `case_wording`, key = sha256 of (prompt version, model, deterministic text), append-only. The same inputs give the same text and the model is called once per narrative. Fallbacks are not stored; a failed hash is remembered in-process so a poll doesn't repeat a paid call.
- `GET /cases` rewrites open cases outside the DB transaction. Staff views (`/jury/teams/{id}/company`) read the cache only. Each case carries `narrative_source` (`template` or `llm`).
- Cost: one Haiku call of about 400 input and 150 output tokens per case instance (about USD 0.001), inside NFR-04.

### 9.5 Web layout and theme (FR-15 rev 2, NFR-01 rev 2)

- **Shell:** a top **event bar** (team, current stage, countdown to the next checkpoint or launch close, cash, messages, agent button), then horizontal tabs (Lab, Casos, Mercado, Caja, Decisiones, Pitch), then the page. On phones the tabs scroll horizontally. The agent opens in a right-side drawer (a bottom sheet on phones).
- **Timeline:** a horizontal strip of schedule items with a marker for "now", on the Lab tab and in an expandable panel from the event bar.
- **Charts:** Recharts (what shadcn charts use), themed with the tokens below.
- **Tokens:** `--background #0d0d0d`, `--surface #141414`, `--surface-2 #1a1a1a`, `--border #1f1f1f` (`#2a2a2a` for inputs), `--foreground #f5f5f5`, `--muted-foreground #9a9a9a` (AA on `#0d0d0d`), `--primary #eec416`, `--primary-foreground #0d0d0d`, `--primary-hover #f5d038`, `--success #3fb27f`, `--warning #f59e0b`, `--danger #ef5350`. Radius: 12 px panels, 8 px controls. Fonts: Space Grotesk (UI, headings), JetBrains Mono (numbers, timers, codes).
- **Motion:** progress fills, unlocks and countdown emphasis, ≤ 300 ms, disabled under `prefers-reduced-motion`.

### 9.5b Rev 3 changes (FR-29, FR-22, FR-34, NFR-01 rev 3)

- **Tokens:** `--primary #f5f5f5` (white actions, dark text), `--brand #eec416` used only for the logo and the timeline's "now" marker. Surfaces `#141414` / `#1a1a1a`, borders `#1f1f1f` / `#2a2a2a`. Charts in white and greys; one highlighted series may use white at full opacity, the rest at lower opacity.
- **Lab canvas:** a page with inline-editable text blocks (autosizing, no boxes). A block saves on blur if its text changed: one `POST /form` per edited block, so a form version reflects a finished thought, not every keystroke. Inline values (price, fee, variable cost, pricing model) are small editable tokens inside sentences; zones and channels are inline tokens with "+". Free notes are saved as `notes` in the workspace (`POST /workspace`), separate from the pitch description, so they never reach the engine.
- **Decisions:** a composer at the top of the journal. ⌘/Ctrl+Enter saves `POST /decisions` with `kind: other`, `summary` = first sentence (≤ 500 chars) and `rationale` = the full text. Alternatives are optional lines.
- **Hypotheses:** an inline list; Enter adds one. Status changes ask for a one-line note inline (no dialog). "Main bet" is a toggle on one row: `POST /hypotheses` gains nothing new; setting it uses a new append-only `hypothesis_bet` row (team, hypothesis, at), latest wins.
- **Agent:** an icon button in the bar, same drawer.

### 9.6 Test seams (rev 2)

- HTTP: schedule save → checkpoint deadline and open case deadline move, a resolved case doesn't (`test_002_fr30_*`). Messages: broadcast vs targeted visibility, withdrawal, 403 for team send (`test_002_fr32_*`).
- Pure: schedule validation, plus "current stage and next deadline at time t" (`test_002_fr31_*`).

## 10. Influencer approach (FR-14, BR-05, BR-06, NFR-03)

Built after the 2026-12-15 sync. The influencer roster and price formula already exist (003 design §2.4); this adds the approach and reply.

- **Config** (`influencer_approach` in `config/market.yaml`): per approach (`collab`, `discount_code`, `paid_post`, `ambassador`) a `price_factor`, `accept_at`, `counter_at` (null = never counters); fit weights; closed pitch categories with Spanish keywords and a fit `bonus`. Nothing is hard-coded.
- **Price (BR-06):** `price = round(followers / 1000 × cost_per_k_usd × price_factor, 2)`. A counter offers `paid_post` at its own factor. No other price is ever offered.
- **Pitch** (optional, ≤ 500 chars) is read into one closed category (`audience`, `value`, `authentic`, `pushy`, `none`). Since rules v2 (18 Dec) an LLM reads it by meaning (role `influencer_pitch`, smart model, cached by input hash in `pitch_classification`, keywords as the fallback), because keywords missed rephrased pitches and read a stray «aprovechá» as pushy. The model only picks the category; the text itself never reaches the reply logic.
- **Fit** = `w_interest × (influencer interest in the team's classified interests) + w_vertical × (otherwise: the influencer's interest is in the team's vertical; rules v2) + w_zone × (the influencer's zones overlap the team's) + pitch bonus`, from the team's current classified canvas (keyword path, the same one the interviews use). The reply is `accept` when fit ≥ `accept_at`, `counter` when fit ≥ `counter_at`, otherwise `decline`. Same canvas, approach and pitch category give the same reply (NFR-03). The stored reply's key carries `RULES_VERSION` (engine/approach.py), so a rules change answers a repeated request under the new rules. A decline names what missed (topic, zones, pushy tone) so the team knows what to change.
- **Wording** (Haiku role `influencer`, off on the fake backend unless `GTMLAB_INFLUENCER_LLM` is set) rewords a deterministic Spanish template. The model gets the decision and price as facts; its text is used only when it passes checks (non-empty, ≤ 400 chars, contains the exact price and no other amount). Anything else falls back to the template.
- **Data:** `influencer_approach` (append-only, RLS like `interview`): team, influencer, approach, pitch category, input key, fit, decision, offered approach, price, wording, `after_launch` (launches done when asked). Repeating the same input returns the stored row.
- **Deal to channel:** the latest `accept` (or `counter`, once the team accepts it with `POST /influencers/approaches/{id}/accept`) for an influencer becomes a deal. In the next launch that includes this influencer, the engine charges the deal price through the existing per-channel `cost_factors`. A deal is used up by the first launch that includes the influencer after it was made. Cash is charged at launch (BR-10), never at the reply.
- **HTTP:** `GET /influencers/approaches/options`, `GET /influencers/approaches`, `POST /influencers/approaches`, `POST /influencers/approaches/{id}/accept`, `GET /influencers/deals`.
- **Web:** inside Mercado › Canales (roster) and Lanzar. The `/equipo` hub lists it as a side quest (#103).
- **Tests:** `test_002_fr14_*`.

## 11. Changelog

- 2026-12-18 (during the event): §10 influencer rules v2 (#194). Teams got too many declines and rephrasing didn't help: partial credit for the team's vertical, lower `accept_at`/`counter_at`, the pitch read by an LLM by meaning (keywords as fallback), declines that say why, and `RULES_VERSION` in the reply key. Simulated over 11 realistic canvases, declines from the team's own vertical fall from 63% to 16%.
- 2026-12-17: FR-09 designed and built (issue #90): `case_assessment`, `cases/assessor.py`, route in §4, eval suite `case_assessor`. No verdict in the output, only strengths, gaps and a rationale, so it does not anchor the juror (ADR-0004).
- 2026-12-15: status synced with `main`. §7 "out of this pass" is partly done: interviews (FR-13, PR #48) and the jury and organizer screens (FR-20, FR-21) exist. Still not built: advisory assessment and juror ruling of case resolutions (FR-09, FR-10, `case_ruling` has no code), influencer approach (FR-14), buyer feedback texts (FR-25), the decision tree view (FR-16) and the `resolve_case` agent tool (dropped with the coach, 004 FR-10). The coach router in the §1 diagram no longer exists. See the 002 requirements changelog for the full list.
- 2026-12-17: added §10 influencer approach (FR-14, #91).
