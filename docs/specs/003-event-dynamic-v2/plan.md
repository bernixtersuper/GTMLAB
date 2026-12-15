# 003 — Event dynamic v2: plan

Status: **approved 2026-12-11; T-00 to T-40 merged on main (PR #44 and later PRs); T-41 (#42) and T-50 (#43) open** · Inputs: [requirements.md](requirements.md), [design.md](design.md), [004](../004-strategic-layer/requirements.md) (PR #6), [roadmap](../../hoja-de-ruta-gtm-lab.md)

Calendar (C-01): today 11 Dec · feature freeze 14 Dec · dry run 15–16 Dec · code freeze 17 Dec · event 18–19 Dec.

## How the work splits (C-02)

Every task is one GitHub issue labelled `spec:003`, one **layer** label (`backend` / `frontend`) and one or more **area** labels. Two epics group them: *Backend* and *Frontend*. Pick a track and work its frontier (tasks whose blockers are closed):

| Track | Who | Tasks |
| --- | --- | --- |
| Motor (engine) | backend person 1 | T-01 → T-05, T-06, T-09, T-10, T-11 |
| Agents + jury/staff backend | backend person 2 | T-07, T-08, T-12 → T-17, T-24 |
| UI | frontend person(s) | T-30 → T-41 (start against the §4 contract and the dev seed; wire to the API when the backend task closes) |

Area labels: `area:motor`, `area:agents`, `area:jurado`, `area:staff`, `area:participantes`, `area:ui-ux`, `area:infra`.

T-00 (merge PR #6) gates every task that touches `/jurado`, `/staff`, the vertical or achievements.

## Tasks

Issues: epics #7 (backend) and #8 (frontend). T-00 #9 · T-01 #10 · T-02 #11 · T-03 #12 · T-04 #13 · T-05 #15 · T-06 #16 · T-07 #14 · T-08 #17 · T-09 #19 · T-10 #18 · T-11 #20 · T-12 #21 · T-13 #22 · T-14 #23 · T-15 #24 · T-16 #25 · T-17 #26 · T-18 #27 · T-19 #28 · T-24 #29 · T-25 #30 · T-30 #31 · T-31 #32 · T-32 #33 · T-33 #34 · T-34 #35 · T-35 #36 · T-36 #37 · T-37 #38 · T-38 #39 · T-39 #40 · T-40 #41 · T-41 #42 · T-50 #43

| ID | Task | Layer · areas | Satisfies | Blocked by | Done when | Target |
| --- | --- | --- | --- | --- | --- | --- |
| T-00 | **Merge 004 strategic layer (PR #6)** | backend+frontend · ui-ux | 004 all | — | PR #6 merged to main | 11 Dec |
| T-01 | **Market config + generator:** `config/market.yaml` (zones, ages, NSE, adopters, channel usage, interests per vertical with sources), deterministic `generate()`, `persona` table + boot/`make market` load | backend · motor | FR-17, NFR-02, A-03 | — | Same seed → same dataset hash; 10,000 personas loaded; distributions printed | 12 Dec |
| T-02 | **Affinity function** (pure) with reason codes | backend · motor | FR-17, NFR-02 | T-01 | Edge cases 69/70/89/90 tested; reasons counted | 12 Dec |
| T-03 | **Channels:** ads (CPC/CTR, targeting), fictitious influencers, university events; deterministic reach; `GET /channels` | backend · motor | FR-17 | T-01 | Budget → reached set is reproducible; reach rates match config | 12 Dec |
| T-04 | **Purchase + referrals + traction sheet** (all fields of the `launch.traction` shape, PMF, LTV/CAC) | backend · motor | FR-17 | T-02, T-03 | One launch end-to-end in a script; < 5 s on 10,000 personas | 13 Dec |
| T-05 | **Launch API:** `POST /launches`, `GET /launches/window`, schedule windows, 4th launch 409, cash charge + revenue, demo seed through the engine | backend · motor, participantes | FR-17, NFR-03 | T-04, T-07 | Team does 3 launches, 4th refused; ledger shows spend and revenue | 13 Dec |
| T-06 | **Calibration + plan B CLI:** 10–15 known ideas, ranking report, `python -m gtmlab_agent.engine run` | backend · motor | NFR-04, NFR-05 | T-05 | Conversion in a credible range; bad idea not first; CLI runs without DB | 14 Dec |
| T-07 | **Classifier (keyword fallback first):** interface, closed enums per vertical, `classification` cache table, B2B and injection flags | backend · agents, motor | FR-18, BR-07, NFR-02 | T-01 | Same canvas → same classification; B2B canvas flagged | 12 Dec |
| T-08 | **Classifier LLM path + evals:** Haiku structured output through the gateway, untrusted wrapping, cache by hash, `evals/classifier` (determinism, injection, B2B) | backend · agents | FR-18 | T-07 | Fake-gateway test: second classify makes no LLM call; eval suite passes under a quoted budget | 14 Dec |
| T-09 | **Encuestas:** `POST/GET /surveys`, 100 random personas, four question kinds, Mom Test inflation, cap per window, `gap` flag | backend · motor, participantes | FR-13, OQ-08 | T-02, T-10 | Same question same answer; hypothetical > behaviour share on same sample | 13 Dec |
| T-10 | **Appended attributes + market query:** `market_attribute`, deterministic `has_attr`, `POST /organizer/market/query`, `GET/POST /organizer/market/attributes`, `/gaps` | backend · motor, staff | FR-11, FR-12, BR-09 | T-01 | "ceguera" 1.5 % ≈ 150 personas, stable across queries | 13 Dec |
| T-11 | **Diario: broadcast market events** + live case to all teams | backend · motor, staff | FR-14, BR-11 | T-04 | Event lowers launch 3 conversion; launches before it unchanged; every team gets the case | 13 Dec |
| T-12 | **Rubric config + scores API + aggregation:** `config/rubric.yaml`, `rubric_score` append-only, `GET /jury/rubric`, `PUT …/scores/{criterion}`, `GET /organizer/scores`, close/reopen | backend · jurado, staff | FR-02, FR-04, OQ-01, OQ-05 | — | 5 jurors → one averaged total, every row kept; closed → 409 | 12 Dec |
| T-13 | **Tie-break:** ties in `/organizer/scores`, `POST /organizer/tiebreaks` | backend · jurado, staff | FR-05, OQ-02 | T-12 | Pair within 2 points flagged; tie-break stored with reason | 13 Dec |
| T-14 | **Rubric evidence API** per criterion | backend · jurado | FR-03, BR-03, BR-04 | T-12 | Adaptabilidad returns pivot/persevere decisions with cited launch/case | 13 Dec |
| T-15 | **Social feed API:** posts, withdrawals, reactions, stickers config, public RLS exception, jury per-team posts | backend · participantes, jurado | FR-06, FR-08, FR-09, BR-10 | — | Cross-team visibility test; own-post reaction 403; double reaction counts once | 12 Dec |
| T-16 | **Alliances:** `/organizer/alliances`, `GET /alliance`, shared channel 50 % in launch | backend · motor, staff | FR-16, BR-12, OQ-09 | T-05 | Allied teams pay half each; non-ally share → 409 | 14 Dec |
| T-17 | **Slide sorpresa API** | backend · staff, jurado | FR-10 | — | Seeded pivot + worse launch → that decision and both conversions | 13 Dec |
| T-18 | **Scheduling pass + consigna content:** schedule items (fuck-up night, consultor, diario, slide), consigna text as config/markdown served to the app | backend · staff, participantes | FR-07, FR-15, FR-19 | — | Items in `GET /schedule`; consigna endpoint returns §6 | 12 Dec |
| T-19 | **Achievements match the roster:** remove rejected nodes, add rule kinds `posts`, `reactions_given`, `alliance`, `surveys`, staff nodes for consultor and fuck-up night | backend · participantes | FR-20, BR-08 | T-00, T-15 | No node references a rejected side quest; new nodes unlock in tests | 14 Dec |
| T-24 | **Jury agent tools for 003 data:** jury Q&A gets `get_rubric_evidence`, real `get_traction`, `get_surveys`; brief cites launches and surveys | backend · agents, jurado | FR-03, 001/FR-13, 001/FR-14 | T-00, T-05, T-14 | "¿Qué dicen sus encuestas?" answered with citations on the fake LLM path | 14 Dec |
| T-25 | **Staff market chat (S):** `POST /organizer/market/chat` (SSE), one tool `query_market`, answers cite the query | backend · agents, staff | FR-11 | T-10 | Fake-LLM graph test calls `query_market`; kill switch disables it | 14 Dec |
| T-30 | **Launch builder UI** + Mercado/Métricas/Canales on real engine data (drop `NotYet` placeholders that the engine now covers) | frontend · participantes, ui-ux | FR-17, FR-16 | T-05 | A team launches from the phone and sees its traction sheet | 14 Dec |
| T-31 | **Encuestas UI** | frontend · participantes | FR-13 | T-09 | Compose, run, see breakdown and history; cap shown | 14 Dec |
| T-32 | **Social tab UI** (feed, post, stickers) + team posts in the jury side panel | frontend · participantes, jurado, ui-ux | FR-06, FR-08, FR-09 | T-00, T-15 | Two teams post and react; jury sees posts read-only | 13 Dec |
| T-33 | **Consigna page + B2C note on the vertical picker** | frontend · participantes, ui-ux | FR-07, FR-01, BR-07 | T-00, T-18 | "Cómo se juega" shows §6; picker shows B2C before confirming | 12 Dec |
| T-34 | **Rubric scoring sheet in `/jurado`** (chips 1–5, anchors, notes, autosave, progress across 10 teams) | frontend · jurado, ui-ux | FR-02, NFR-01 | T-00, T-12 | A juror scores a team in < 2 min; reload keeps scores | 13 Dec |
| T-35 | **Evidence drawer per criterion** in `/jurado` | frontend · jurado | FR-03 | T-34, T-14 | Adaptabilidad opens the team's pivot decisions with triggers | 14 Dec |
| T-36 | **Staff scores board** (totals, ties, close/reopen, tie-break dialog) | frontend · staff, jurado | FR-04, FR-05 | T-00, T-13 | Organizer closes scoring and records a tie-break | 14 Dec |
| T-37 | **Staff market tools** (query, attribute append, gaps list; chat if T-25 lands) | frontend · staff | FR-11, FR-12 | T-00, T-10 | Consultor answers a count question in < 1 min | 14 Dec |
| T-38 | **Staff diario + alliances panels** | frontend · staff | FR-14, FR-16 | T-00, T-11, T-16 | Organizer publishes an event and registers an alliance | 14 Dec |
| T-39 | **Slide sorpresa print view** | frontend · staff | FR-10 | T-00, T-17 | Prints one plain card per team | 14 Dec |
| T-40 | **Interviews UI (002/FR-13)** on engine personas | frontend · participantes | 002/FR-13 | T-02, T-30 | Mercado's interviews placeholder replaced with persona profiles from the team's ICP | 14 Dec |
| T-41 | **UI/UX pass:** 375 px check of new team screens, empty/loading/error states, copy in voseo, consistent tabs | frontend · ui-ux | 002/NFR-01, 004/NFR-02, NFR-03 | T-30, T-31, T-32, T-33 | Checklist done on a phone and a laptop; issues filed for leftovers | 14 Dec |
| T-50 | **Deploy 003:** migrations, market load and config on sa-east-1; cost quoted first | backend · infra | C-01 | T-05 | Dry-run URL launches with the engine | 15 Dec |

## Critical path

T-01 → T-02/T-03 → T-04 → T-05 → T-06 (calibration) → T-50 → dry run. Everything else hangs off T-05 or is independent (T-12, T-15, T-17, T-18). If T-05 slips past 13 Dec, cut T-16 (alianza) and T-40 first, then T-25.
