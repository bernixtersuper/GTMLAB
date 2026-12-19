# 003 — Event dynamic v2: design

Status: **approved 2026-12-11; built on main (PR #44, PR #67 launch windows); deploy #43 and dry run #68 open** · Requirements: [requirements.md](requirements.md) (approved) · Plan: [plan.md](plan.md)

Same service, database, auth and web app as [002 design](../002-startup-cases-and-workspace/design.md), plus the roles, `/jurado` and `/staff` areas from [004 design](../004-strategic-layer/design.md) (PR #6). Everything new is a **platform router** (no LLM, works with the kill switch on) except the classifier (FR-18) and the optional staff market chat (FR-11 S part), which go through the existing LLM gateway.

## 1. Architecture and seams (C-02)

```
web/ ── team tabs (Lab, Mercado, Encuestas, Social, Cómo se juega)
     ── /jurado (rubric, evidence, posts)      ── /staff (scores, market, diario, alianzas, slide)
          │ fetch + Bearer (contract §4, fixed first)
agent service (FastAPI)
  ├─ engine/          pure, deterministic, no DB: market gen, affinity, channels, purchase, traction, survey
  ├─ engine_store.py  DB adapter: load personas, persist launches/surveys/attributes/events
  ├─ classify.py      LLM classifier behind the gateway + hash cache + keyword fallback
  ├─ rubric.py · social.py · alliances.py · surprise.py
  └─ routers/ launch.py · market.py · rubric.py · social.py
       │
   Postgres (RLS per team; posts/reactions public by BR-10)
```

**Seams that let two people work in parallel:**

1. `engine/` is a pure Python package: `run_launch(market, classified_form, budget, events, seed) -> Traction`. Unit-tested without a database. Whoever owns the engine never touches routers until the launch ticket.
2. The HTTP contract in §4 is fixed by this document. Frontend tickets build against it with fixtures or the dev seed before the backend lands; the backend is done when the contract tests pass.
3. The classifier is an interface `classify(form, vertical) -> Classification`. The engine tickets use the keyword fallback; the agentic ticket swaps in the LLM path behind the same interface.

**Migrations** start at `012_` because PR #6 uses `010_` and `011_`. The runner applies by file name, so order across branches is safe.

## 2. Market engine (FR-17, NFR-02–05, ADR-0001)

All numbers below are config defaults in `config/market.yaml`, calibrated in the calibration ticket (NFR-04). Currency is USD throughout (propuesta § calibración).

### 2.1 Market generation (roadmap B1–B3)

- `config/market.yaml` holds: zones (from `cases.yaml` `game.zones`) with population weights; age bands; socioeconomic levels (NSE) with monthly disposable budget ranges in USD; Rogers adopter shares (2.5/13.5/34/34/16); channel usage rates by age band (Instagram, TikTok, university events); the **interest list per vertical** (id, label_es, prevalence, age skew, source or `estimate`). The lists follow the vertical names in `config/verticals.yaml` (004/BR-01). Vertical C is **Salud y bienestar** since PR #46 (it was “cosas que se conectan”), so its interests are health and wellbeing ones (list in §11). Without a matching interest the classifier returns an empty set and affinity stays under the buy bar of 70.
- `engine/market.py::generate(cfg, seed=20261218, n=10_000) -> list[Persona]` is deterministic (`random.Random(seed)`). `Persona = {id, zone, age, nse, budget_usd, adopter, interests: set[str], channels: set[str]}`.
- Loaded into table `persona` at boot if empty (or by `make market`), with a `market_version` row recording seed and config hash. Personas are immutable.

### 2.2 Appended attributes (FR-12, BR-09)

Table `market_attribute` *append-only*: `key`, `label_es`, `prevalence` (0–1), `by_segment jsonb` (optional overrides per zone / age band / NSE), `source`, `added_by`, `added_at`. **Values are not stored**: `has_attr(persona, attr) = hash01(persona.id, attr.key) < prevalence_for(persona)`, where `hash01` is a stable SHA-256 → [0,1). Same persona, same value, forever; no rewrite of the persona table. A launch only reads attributes with `added_at <= ran_at` (it never changes a past launch).

### 2.3 Affinity (roadmap C1)

`affinity(persona, cf: ClassifiedForm, events) -> (score 0–100, reasons[])`, pure. Components, weights in config:

| Component | Signal |
| --- | --- |
| interest | persona has any of `cf.interests` (main driver) |
| age fit | persona age inside `cf.target_age` |
| price vs budget | `price_usd / effective_budget` (events scale the budget, §2.6) |
| adopter × innovation | high innovation favours innovators/early adopters |
| zone served | persona zone in the canvas `zones` (else not reachable at all) |

Each component that pulls the score down adds a reason code (`low_affinity`, `price_vs_income`, `age_mismatch`, `late_adopter`), counted in the traction sheet.

### 2.4 Channels (roadmap C2) and alliances (FR-16)

A launch budget is `{instagram_usd, tiktok_usd, influencers: [{id, shared_with?}], events: [{id, shared_with?}]}`.

Two steps: a channel decides who **sees** the product (`reached`) and, among them, who **clicks** (`clicked`). Affinity then decides which clickers buy (§2.5). Every number lives in `channel_buys` of `config/market.yaml`; the funnel constants are under `channel_buys.funnel`.

- **Ads (Instagram/TikTok):** the budget buys real-world media: `clicks_real = budget / cpc`, `impressions_real = clicks_real / ctr`. One persona stands for `people_per_persona` (K = 40) real people, and each reached person sees the ad `ad_frequency` (2.5) times, so `reached = impressions_real / (ad_frequency × K)` personas and `clicked = reached × ctr × ad_frequency` (= `clicks_real / K`). The engine picks the reached set deterministically: personas who use the channel, live in served zones and match the targeting derived from `cf` (interests, age), ranked by `hash01(team_id, launch_no, channel, persona.id)`; untargeted fill comes from the rest of the channel's users, and the count is capped by the channel's users in the served zones (a warning says so). Defaults: CPC USD 0.40, CTR 1.8 %.
- **Influencers:** fictitious roster in config (name, interest, followers, zone mix). Cost = followers / 1000 × USD 15; `reached = followers × reach_rate` personas (nano 1.8 %, micro 0.5 %), drawn from personas with that interest in the served zones; `clicked = reached × influencer_click_rate` (6 %).
- **University events:** fixed cost and `reach` personas aged 18–25 in the event's zone; `clicked = reached × event_engage_rate` (15 %, people who stop at the stand).
- **Who clicks:** `round(reached × rate)` personas, drawn by weighted sampling without replacement on `hash01(team_id, launch_no, channel + "/click", persona.id)`. A persona with one of the product's interests is `interest_click_weight` (3) times as likely to click as one without. Same inputs give the same ids in the same order.
- **Shared buy:** if `shared_with` names the team's registered ally (`alliance` table), the cash charge is 50 %; reach is computed independently for each team's product. Not allied → 409.

### 2.5 Purchase, referrals and traction (roadmap C3, C4)

- A reached persona buys if `affinity >= 70`. Buyers with `affinity >= 90` refer 2 personas (deterministic pick: same zone, shared interest, not yet reached), who buy if `>= 70`. One referral round.
- `Traction` keeps the existing `launch.traction` JSON shape (web `Launch` type) and fills every field: `reach, clicks, buyers, conversion, cac, revenue_usd, ltv_usd (price × 12), ltv_cac, pmf_pct (share of buyers with affinity ≥ 85, Sean Ellis proxy), by_zone[], by_channel[], reasons[]`. Plus `engine_version` and `inputs_hash`.
- Spend is charged to cash (`category: launch` / `influencer`) and revenue booked (`category: revenue`) in the same transaction as the `launch` row. Insufficient cash refuses the launch (002/BR-11).

### 2.6 Broadcast market events (FR-14, BR-11)

Table `market_event` *append-only*: `id, kind ('budget_shift'), params jsonb ({factor: 0.85}), headline_es, published_by, published_at`. A launch applies every event with `published_at <= ran_at`, in order: `budget_shift` multiplies `budget_usd`. Publishing also creates a live case (002 `case_def` source `live`, `targets null`) from the headline, so every team gets the diario as a case. Withdrawal is a new event with the inverse factor (no deletes).

### 2.7 Encuestas (FR-13)

A survey is one question with 2 to 6 team-written options, answered by 100 personas from the whole market. `POST /surveys {wording, answer_mode: 'single' | 'multiple', options: [text]}`. The engine stays deterministic (ADR-0001): the LLM only classifies option text, never decides who answers what.

**Option categories.** `config/market.yaml` `survey_categories:` is a closed list; each entry has `id`, `label_es`, `hypothetical` (bool), `keywords` (fallback) and a `rule` that says how a persona answers yes. Rule kinds (code, closed): `interest` (persona has the option's interest), `affinity` (affinity to the team's product ≥ `surveys.hypothetical_threshold`), `price_fit` (price ≤ `behaviour_budget_share` of budget), `price_stretch` (price above that share), `channel` (persona uses the option's channel), `adopter` (persona's adopter type is in a list), `none` (persona has none of the vertical's interests). Organizers add categories by adding an entry that reuses a rule kind. First set: `past_behaviour` (interest ∧ price_fit, faithful), `hypothetical_intent` (affinity, hypothetical), `price_sensitivity` (price_stretch), `channel_preference` (channel), `switching_cost` (adopter late majority or laggard), `no_need` (none).

**Classification.** One `survey_options` call (Haiku, structured output, enums closed to the categories, the team's vertical interests and the channels) classifies all options of a survey, returning `{category, interest, channel}` per option. Cache key: sha256 of vertical, the normalized options and the category ids, in table `option_classification` (migration 029, append-only, `system` writes, like `classification` in §3). Any LLM failure, refusal, output outside the enums, kill switch or spend cap falls back to keywords (word match over `keywords`, interest by the vertical's classifier keywords, channel by channel id), and the fallback is cached too. Option text goes in as untrusted data inside `<opciones>`.

**Answers.** The sample is the first 100 personas ranked by `hash01(team_id, 'poll', survey_key, persona.id)`; `survey_key` is the normalized wording, mode and options. For each option the persona's base answer comes from its category rule. For a hypothetical category a base "no" flips to "yes" with probability `surveys.hypothetical_inflation` (default 0.25), drawn from `hash01(team_id, 'poll-inflate', survey_key, option_index, persona.id)`: inflated on purpose, same inputs give the same flips. Multiple answer: each option is independent. Single answer: each persona picks one option among those it said yes to, by `hash01(team_id, 'poll-pick', survey_key, persona.id)`; personas with no yes go to an implicit "Ninguna de estas" bucket, so a single-answer survey adds up to 100%.

**Archetypes.** `config/market.yaml` `archetypes:` lists, per vertical, 4 to 6 rules in order; the first whose conditions all hold wins, and the last has no conditions (catch-all), so every persona has exactly one. Conditions use the persona dimensions only: `zones`, `age_min`, `age_max`, `nse`, `interests_any`, `budget_min`, `adopters`. Decision: rules, not clustering, because a reviewer can read them and they never move when the dataset is regenerated with the same seed. Appended attributes (§2.2) are not conditions: they arrive during the night and would move people between archetypes, which breaks comparing teams. Each rule has `id`, `label_es` and `description_es` (voseo). `GET /surveys/archetypes?vertical=` returns the cards: share of the whole market, typical zone, age band and NSE (the most frequent), top 3 interests of the vertical, and the description.

**Result.** Stored in `survey.result`: `{version: 2, sample_size, answer_mode, options: [{index, text, category, hypothetical, yes, pct, by_archetype: [{id, n, yes}], by_zone: [..], by_age: [..], by_nse: [..]}], none: {..}, archetypes: [{id, n}]}`; percentages are yes over the persona count of the segment, 1 decimal. The UI shows archetypes first and lets the team switch the breakdown between zone, age band and NSE. Stored in `survey` *append-only* (migration 029 adds `answer_mode`, `options`, `classification`, `vertical` and the kind `poll`). Cap per launch window and cost from config (OQ-08, unchanged); a repeated survey returns the stored row.

**Legacy.** Rows with `question_kind` interest, behaviour, hypothetical or attribute (§2.7 before 2026-12-17) are kept and rendered through the old result shape (`legacy: true` in the API); the Encuestas screen shows them in a "Encuestas anteriores" list. The API still accepts the old body so data gaps (BR-09, `gap: true`) keep working, but the builder only offers the new form.

**Jury.** `GET /jury/teams/{id}/surveys`, the evidence rows and the brief's survey rows carry the options with their percentages, the category and the best-answering archetype, so a juror can compare the team's ICP with it (cited as `s:<id>`).

### 2.8 Launch windows (FR-17)

**One launch per window, three windows** (decided in #62). Window 1 runs until `cierre-l1`, window 2 from `cierre-l1` to `cierre-l2`, window 3 from `cierre-l2` to `cierre-l3`; the close times come from the saved schedule (002 `schedule.py`), which staff can move live. At close time `t`, `t` already belongs to the next window; after `cierre-l3` there is no window.

- Launches stack (changed 2026-12-18, during the event): inside window `n` a team may launch while it has done fewer than `n` launches, and at most three times in all, so a missed window's launch carries over. With no launch left in the current window → 409 "Ya lanzaste en esta ventana. La próxima ventana abre a las HH:MM." (no next window: "No quedan más ventanas"). A launch after `cierre-l3` → 409 "La última ventana de lanzamiento cerró a las HH:MM." A 4th launch → 409 "Ya hiciste los 3 lanzamientos."
- A team that misses a window can still launch in a later one, and loses only the missed window's launch. A team with no launches at 22:35 launches in window 2 and again in window 3 (2 launches in total). Launch numbers stay sequential per team (1, 2, 3 = its 1st, 2nd, 3rd launch), independent of the window number.
- The window of a launch is stored on the row (`launch.window_no`, migration 023), so staff moving a close afterwards doesn't change which window a past launch used. Rows from before 023 have it null and fall back to the window of `ran_at` under the current schedule.
- `GET /launches/window` returns `next_launch_no`, `window_no` (the window the clock is in, null after the last close), `closes_at` (its close), `open` (a window is open), `can_launch` (open, a launch left and none yet in this window), `launched_in_window`, `next_opens_at` (when the next window opens, null in window 3), `cash_usd`, `launches_done`, `max_launches`.
- Lanzar shows: the builder when `can_launch` (with a note when earlier windows were missed); the window card plus when the next window opens when the team already launched in this window; only the window card and the Resultados warning after the last window or with 3 launches done.

The provisional `launch` table becomes the engine's table (same columns plus `budget jsonb`, `classification_hash`, `engine_version`, `window_no`); `seed_demo_team.py` calls the engine, in two passes (launch 1 inside window 1, launch 2 after restarting the service with a clock inside window 2).

### 2.9 Plan B (NFR-05)

`python -m gtmlab_agent.engine run canvas.yaml --budget budget.yaml` prints the traction sheet using the same market and keyword classifier, no database.

## 3. Classifier (FR-18, roadmap D1) — agentic

- Input: canvas fields (`problem, value_prop, icp, price_usd, pricing_model, zones, channels`) and the team's vertical. Output (structured, closed enums): `interests[]` (only ids inside the vertical's list), `target_age {min,max}`, `nse[]`, `innovation (low|mid|high)`, `market (b2c|b2b|unclear)`, `injection_suspected bool`.
- Haiku through the existing gateway (`role: classifier`), canvas wrapped as untrusted text (001 `<team_message>` pattern). Cached in table `classification (input_hash pk, output jsonb, model, created_at)`: the same canvas never calls the LLM twice (propuesta § temperatura 0).
- Keyword fallback (`classify_keywords`) when the kill switch is on, the backend is `fake`, or the LLM fails validation. Tests use it.
- `market != b2c` or `injection_suspected` → row in 001 `flag` (staff see it in `/staff`); the launch still runs (BR-07: staff decide).
- Evals: `evals/classifier/` (determinism, injection, B2B detection), run only with a quoted budget (CLAUDE.md).

## 4. HTTP contract (fixed first; C-02)

All JSON. Errors: 403 role/team, 404, 409 rule conflict (`{detail_es}`), 422 validation. Times ISO-8601 with offset.

### Team

| Route | Body / response | FR |
| --- | --- | --- |
| `GET /launches` | `[Launch]` (existing shape, §2.5) | FR-17 |
| `GET /launches/window` | `{next_launch_no, closes_at, open: bool, cash_usd, launches_done, max_launches}` | FR-17 |
| `GET /channels` | `{ads: [{id, label_es, cpc_usd, ctr}], influencers: [{id, name, interest, followers, cost_usd}], events: [{id, label_es, zone, cost_usd, reach}]}` | FR-17 |
| `POST /launches` | `{instagram_usd, tiktok_usd, influencers:[{id, shared_with?}], events:[{id, shared_with?}]}` → `Launch` · 409 window closed / no cash / not allied | FR-17, FR-16 |
| `GET /surveys` · `POST /surveys` | `{wording, answer_mode, options[]}` → `{id, sample_size, answer_mode, options[{text, category, hypothetical, pct, by_archetype[], by_zone[], by_age[], by_nse[]}], archetypes[]}` (legacy body `{question_kind, target, wording}` still accepted) | FR-13 |
| `GET /surveys/archetypes` | → the team's vertical archetype cards | FR-13 |
| `GET /feed` | `[{id, team: {id, name, vertical}, kind, url, caption, created_at, reactions: {sticker: count}, mine: [sticker]}]` (all teams) | FR-08, FR-09 |
| `POST /posts` · `POST /posts/{id}/withdraw` | `{kind: reel|video|post, url, caption}` | FR-08 |
| `POST /posts/{id}/reactions` · `DELETE /posts/{id}/reactions/{sticker}` | `{sticker}` · own post → 403 | FR-09 |
| `GET /stickers` | `[{id, label_es, emoji}]` | FR-09 |
| `GET /alliance` | `{ally: {id, name} | null}` | FR-16 |

### Jury (juror; mentor and organizer read)

| Route | Body / response | FR |
| --- | --- | --- |
| `GET /jury/rubric` | `{criteria: [{id, title_es, question_es, anchors: {1..5}, evidence: [source]}], weights, tie_margin, closed: bool}` | FR-02 |
| `GET /jury/teams/{id}/scores` | my latest score per criterion `{criterion: {score, note, at}}` | FR-02 |
| `PUT /jury/teams/{id}/scores/{criterion}` | `{score 1–5, note}` → appends a row; 409 when scoring is closed | FR-02, FR-04 |
| `GET /jury/teams/{id}/evidence?criterion=` | `[{type: decision|case_resolution|launch|cash|form|survey, id, at, title_es, summary_es, link}]` | FR-03 |
| `GET /jury/teams/{id}/posts` | same items as `/feed`, one team | FR-06 |

### Staff (organizer writes; mentor reads)

| Route | Body / response | FR |
| --- | --- | --- |
| `GET /organizer/scores` | `{teams: [{id, name, total, by_criterion, jurors_scored}], ties: [[a, b, diff]], closed}` | FR-04, FR-05 |
| `POST /organizer/scores/close` · `/reopen` | — | FR-02 |
| `POST /organizer/tiebreaks` | `{teams: [a, b], winner, reason}` | FR-05 |
| `POST /organizer/market/query` | `{zone?, age_min?, age_max?, nse?, interests?, attributes?}` → `{count, total, by_zone, by_age, by_nse}` | FR-11 |
| `GET/POST /organizer/market/attributes` | `{key, label_es, prevalence, by_segment?, source}` | FR-12 |
| `GET /organizer/market/gaps` | survey questions flagged `gap` | FR-12 |
| `POST /organizer/market/chat` (SSE) | natural-language question → answer citing the query it ran (S, LLM) | FR-11 |
| `GET/POST /organizer/market/events` | `{kind, params, headline_es}` | FR-14 |
| `GET/POST /organizer/alliances` | `{team_a, team_b}`; 409 if either already allied | FR-16 |
| `GET /organizer/teams/{id}/surprise-slide` | `{decision, evidence[], before: {launch_no, conversion, buyers}, after: {...}}` | FR-10 |

## 5. Rubric and scoring (FR-02–FR-05)

- `config/rubric.yaml` mirrors [`rubrica-jurado.md`](rubrica-jurado.md) (ids `problema, icp, precio_canales, adaptabilidad, pitch, competencia`; anchors; `evidence` sources per criterion: `adaptabilidad → [decision, case_resolution, launch]`, `precio_canales → [launch, cash, form]`, `icp → [form, survey, submission:cp1]`, `problema → [form]`, `pitch` and `competencia → []` = pitch only). The markdown file stays canonical for content; a test checks both list the same six criteria.
- Table `rubric_score` *append-only*: `juror_id, team_id, criterion, score smallint check 1–5, note, created_at`. The latest row per `(juror, team, criterion)` counts.
- Aggregation: juror total = Σ weight × score over the six (only complete sheets count); team total = mean of complete juror totals; `jurors_scored` shown. Ties: any pair with `|diff| <= tie_margin`.
- `rubric_tiebreak` *append-only* and `app_flag` key `scoring_closed`.
- Evidence (FR-03) is a read-only query per source type over existing tables; adaptabilidad returns `kind in (pivot, persevere, case, product)` decisions with their cited launch/case.

## 6. Social tab (FR-06, FR-08, FR-09, BR-10)

- Tables `post` and `post_withdrawal` (*append-only*), `reaction (post_id, team_id, sticker, created_at)` plus `reaction_removal`; effective reaction = latest event per `(post, team, sticker)`. Stickers in `config/social.yaml`.
- RLS: `post` and `reaction` readable by any authenticated role (explicit BR-10 exception, with a test), writable only by the owning team. URLs validated (`https://` only, rendered as links, never embedded or fetched server-side).

## 7. Slide sorpresa (FR-10)

Pure function over the decision log and launches: candidate decisions `kind in (pivot, persevere)`; pick the first whose next launch moved conversion against the decision's direction; else the latest pivot; else the latest decision. Output is plain content; the staff page prints it with CSS print styles (one card per page).

## 8. Schedule (FR-15, FR-19)

`config/schedule.yaml` gains `kind: event` items: `fuck-up-night` 23:15–23:45 (inside `cena`), `consultor` 00:00–04:30, `diario` 03:30 (before `cierre-l3` 04:30), `slide-sorpresa` 06:00. Social tab is always open, no item.

## 9. Web (frontend tickets)

| Area | Route / component | FR |
| --- | --- | --- |
| Team | `/equipo/lanzar` launch builder (channel budget, influencers, events, shared toggle, cost preview vs cash, confirm) → result in Mercado/Métricas | FR-17, FR-16 |
| Team | `/equipo/encuestas` question composer (kind picker, wording), results with breakdown, history | FR-13 |
| Team | `/equipo/social` feed, post form, sticker bar | FR-08, FR-09 |
| Team | `/equipo/consigna` "Cómo se juega" (§6 text); B2C note on the 004 picker | FR-07, FR-01 |
| Team | Replace `NotYet` placeholders in Mercado/Canales/Métricas with engine data | FR-17 |
| Jury | Rubric sheet in the 004 jury side panel (six criteria, 1–5 chips, anchors on hover/tap, note, autosave), evidence drawer per criterion, team posts | FR-02, FR-03, FR-06 |
| Staff | Scores board (totals, ties, close/reopen, tie-break dialog) | FR-04, FR-05 |
| Staff | Market: query form, attribute append, gaps list, optional chat | FR-11, FR-12 |
| Staff | Diario publisher, alliances table, surprise slide print view | FR-14, FR-16, FR-10 |

Follows 002/NFR-01 and 004/NFR-02/03: dark theme, Rioplatense copy, team screens usable at 375 px, jury and staff laptop-first.

## 10. Test seams

- `engine/` unit tests: generation determinism (same seed → same hash), affinity edge cases 69/70/89/90 (roadmap C3), channel reach counts, referral round, attribute prevalence ± tolerance, event factor applied only after publish. Names `test_003_fr17_*`.
- HTTP tests against Postgres: launch window and 4th launch 409, cash charge and revenue, shared channel 50 %, survey same-question-same-answer, posts visible across teams but not other team data, reaction on own post 403, rubric append-only and aggregation, scoring closed 409, role guards.
- Classifier: cache hit on same canvas (no second LLM call on the fake gateway), fallback with kill switch, flags raised.
- Calibration script (`make calibrate`) runs 10–15 known ideas and prints a ranking (NFR-04); not part of `make test`.


## 11. Implementation notes (2026-12-11, PR #44)

What the build changed or pinned down, against the sections above. The code is the reference; these notes keep the design honest.

**Engine funnel (§2.4–2.5, T-06).** Two steps, as the propuesta asks:

- Persona scale `people_per_persona` K = 40 (config `channel_buys.funnel`). The census ratio (~1,300) left USD 1,000 of ads with about 2 persona clicks, too few to read. At 40, one buying persona is roughly one real buyer. Candidate for an ADR.
- Ads: real clicks = budget / CPC, impressions = real clicks / CTR (reported only). Reached personas = impressions / (`ad_frequency` 2.5 × K), targeted first, capped by the channel's users in served zones. Clickers ≈ real clicks / K, picked deterministically with interested personas 3× as likely to click.
- Influencers: reach = followers × reach_rate (in personas), 6 % click. Events: fixed reach, 15 % engage.
- Only clickers can buy, at affinity ≥ 70. Referrals skip the click step. Buyers are attributed to their first click; traction `clicks` counts unique clicking personas.
- New reason `no_click` ("Lo vio pero no hizo clic"). B2B canvases get `affinity.b2b = −45`.
- `ENGINE_VERSION = 003-launch-2`. `make calibrate` runs 15 known ideas (good median conversion 5.3 %, mid 2.5 %, bad 0.2 %; CAC USD 13–57 for good/mid).
- Known limits: LTV = price × 12 ignores churn and one-off pricing; a broad declared age range isn't penalised.

**Affinity (§2.3).** `affinity(persona, cf, *, budget_factor, cfg)`: the caller multiplies the factors of market events in force; the function stays pure.

**Attributes (§2.2).** `has_attr = hash01(persona.id, "attr", key) < prevalence`. Segment override precedence: zone > age band > NSE > overall.

**Launch API (§2.8, T-05).** Errors use `{detail}` (the web client reads it), not `{detail_es}`. Rules decided in #62 (2026-12-15): one launch per window, windows `cierre-l1` / `cierre-l2` / `cierre-l3` from the saved schedule, a missed window loses only its own launch, launch numbers sequential, max 3. The earlier implementation (launch `n` accepted while `now < cierre-l{n}` and `n−1` done) let launches 2 and 3 run inside window 1 and made a missed window 1 permanent; both are gone. The window is stored on the launch row (migration 023).

**Alliances (§2.4, T-16, #45).** A shared influencer/event buy costs each ally 50 %; the traction sheet (spend, CAC, LTV/CAC) uses the paid amount. Ads can't be shared. One active alliance per team; staff can dissolve with a reason.

**Market events (§2.6, T-11).** A withdrawal is a new row pointing at the event it cancels (`withdraws`), excluded from the product of factors. Encuestas use the same factor, but a repeated question returns its stored answer.

**Encuestas (§2.7, T-09).** `GET /surveys/options` lists valid interest targets and cap usage for the composer. Gaps don't use the cap. Once organizers append the attribute, the same question is recomputed and stored as a new row.

**Social (§6).** One `reaction_event` table (`add`/`remove`, latest per post × team × sticker wins) instead of `reaction` + `reaction_removal`.

**Staff (§4).** `GET /organizer/market/catalog` lists zones, age bands, NSE and interests for the query form. `GET /organizer/teams/{id}/classification` classifies a team's canvas on demand.

**LLM roles.** `classifier` and `market_chat` are new gateway roles (Haiku, low effort), widened in `llm_call_role_check` by migrations 017 and 018. Eval suites not yet run on Bedrock: `classifier` (~USD 0.012 per run) and `voseo` after the jury prompt change (~USD 0.05).

**Migrations.** 012 market · 013 rubric · 014 social · 015 classification · 016 market_attribute · 017 survey and llm_call classifier role · 018 market_chat role · 019 launch columns · 020 market_event · 021 alliance.

**Vertical C interests (§2.1, PR #46, PR #53).** `verticals.c` in `config/market.yaml` held the IoT-era interests after the rename to Salud y bienestar. PR #53 replaced them on `urielsv/003-event-dynamic-impl` with twelve health and wellbeing interests, all `source: estimate`: `salud_mental`, `actividad_fisica`, `nutricion`, `sueno`, `estres_meditacion`, `cuidado_personal`, `consultas_medicas`, `monitoreo_salud`, `salud_sexual`, `correr_aire_libre`, `suplementos`, `cuidado_mayores`. The calibration ideas for vertical C need the same update, because `make calibrate` does not catch the mismatch.

**Persona generation and interest counts (§2.1).** `generate()` draws one random number per interest, in config order, for every persona. Changing the number of interests in any vertical therefore shifts the random stream and reshuffles every persona, not only that vertical's. Calibration ideas may then need retuning. When PR #53 changed vertical C, `bootcamp-programacion` in `agent/scripts/calibration_ideas.yaml` was retuned from 35 to 18 for this reason. Rerun `make calibrate` after any change to an interest list.

**Interviews (002/FR-13, issue #41, PR #48).** Backend contract: `GET /interviews/options`, `GET /interviews`, `POST /interviews {profile, question_id}` (201 new, 200 repeated, 409 over cap, 422 bad input), all team-scoped. A profile is `profile_size` personas (10) matching filters (zone, age range, NSE, interest) or, by default, the team's ICP from its classified canvas. The sample is ranked by `hash01(team_id, "interview", profile_key, persona.id)` and answers reuse `engine/survey.answer` (past questions faithful, hypothetical ones inflated). No LLM. Stored in append-only table `interview` (migration 022), config under `interviews:` in `config/market.yaml`. Decisions for the spec owner: (1) sample size 10, with a yes/no per persona plus the share; (2) cap of 30 distinct (profile, question) answers per launch window, repeats free; (3) the ICP profile includes zones, age range, NSE and interests, so a canvas change makes a new profile; (4) closed four-question menu (`past_paid`, `past_interest`, `hyp_buy`, `hyp_recommend`) with wording to review; (5) no cash cost per interview; (6) migration number 022 may need renumbering if parallel branches collide.

**Encuestas rebuilt (§2.7, #78, 2026-12-17).** Decisions from the owner on #78: team-written options mapped by the LLM to config-defined closed categories, fixed archetypes per vertical with cards, one-dimension breakdown, Mom Test inflation kept, determinism and the OQ-08 cap kept. Migration 029 (025 and 026 are taken by open PRs, 027 and 028 are on main).
