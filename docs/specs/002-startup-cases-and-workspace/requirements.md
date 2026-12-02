# 002 — Startup cases and team workspace: requirements

Status: **approved 2026-12-02** (OQ-01 pending with engine owners) · Owner: Uriel · Target: same calendar as 001 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec)

Builds on [001](../001-gtm-lab-agent/requirements.md). IDs here are new and permanent. 001 IDs are cited as `001/FR-04`.

## 1. Purpose

Teams should feel they are running a startup, not filling in forms or chatting with a bot. During the night the platform hands each team **cases**: realistic problems an early-stage startup runs into. Examples: "you sell in CABA but not in Zona Norte, why?", "card fees eat your margin", "expanding to Córdoba brings a provincial rule you didn't plan for". The team analyses the case, decides what to do, and the **product changes** as a result. Every step is tracked, so the jury can read how the product evolved and why.

The same release adds the team-facing web app (tabs) and the team's own **workspace** (the "Demo" tab: brief, deck, landing page, description), which the jury also reads.

## 2. Actors

Same as 001 §2. In addition:

| Actor | Role in this spec |
| --- | --- |
| Team | Receives cases, resolves them, interviews personas and influencers through closed questions, keeps its workspace. |
| Juror | Can publish a case to all teams or chosen teams at any time. Rules on case resolutions **after** the night, not live (see OQ-05 resolution). |
| Organizer | Maintains the case library (templates and triggers), publishes cases, monitors. |
| Engine | Supplies the data that triggers cases and the outcome of every product change. Owned by fronts 1–2 (see A-01, OQ-01). |

## 3. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | A case never decides an outcome. Whether a change works (sales, conversion, reach in a zone) comes from the engine on the next launch (001/BR-01, ADR-0001). The LLM may only write or personalise a case's text. |
| BR-02 | Whether a case fires for a team is decided by deterministic rules over that team's data (engine output, form, time, zones). Same data, same cases. |
| BR-03 | Every case resolution creates entries in the append-only decision log (001/BR-09), linked to the case. The jury can tell which product changes came from which case. |
| BR-04 | A product change made while resolving a case creates a new version of the team's form. Earlier versions are kept and viewable. Each launch records the form version it ran with. |
| BR-05 | Persona and influencer interactions are closed: the team picks a profile and a question or approach from a fixed menu (or writes one that is classified into a closed category). The answer's content comes from persona or influencer attributes. The LLM only words it. No free chat. |
| BR-06 | Influencer price and reach follow the published formula (propuesta § calibración: followers ÷ 1,000 × USD 10–20, reach = followers × calibrated rate). An influencer's reply never offers a different price unless the formula does. |
| BR-07 | The market is Argentina only. Expansion means moving into new zones inside Argentina (for example CABA → GBA → Córdoba). Zone-specific rules in cases are simplified and fictionalised for the game, and the UI says so. |
| BR-08 | A case resolution is ruled by a human juror (ADR-0004). The agent may give an advisory assessment, which teams never see (001/OQ-04). |
| BR-10 | Every team starts with the same cash (default USD 10,000, confirm) and the same market. Launch budgets, influencer deals, interview packs beyond the free cap and zone expansion are paid from it. An action the team can't afford is refused, never put on credit. |
| BR-11 | Cash moves only through an append-only ledger: each entry has an amount, a reason and the action, launch or case that caused it. The balance is always the sum of the ledger. |
| BR-09 | Team isolation (001/BR-06) also covers cases, interviews and workspaces. A broadcast case is shown to each team on its own. Teams never see each other's resolutions or uploads. |

## 4. Functional requirements (FR)

### Cases

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-01 | M | **Case library.** Case templates live in versioned config that organizers can edit without a redeploy (like 001/FR-16). A template has: title, narrative (Spanish), category, required or optional, deadline rule, trigger, the questions the team must answer, which form fields it may change, and rubric hints for the jury. | A new template added to config appears in the organizer view and can fire without a redeploy. |
| FR-02 | M | **Deterministic triggers.** A trigger is one of: always (at a time or launch window), after launch N, or a condition over engine output or the form (for example "conversion in zone Z < X% while overall ≥ Y%", "card fee share of price > N%", "team added a new zone"). | Given a seeded team whose launch shows low conversion in one zone, the zone case fires. Re-evaluating with the same data fires nothing new. |
| FR-03 | M | **Live publish.** A juror or organizer can write a case during the event and publish it to all teams or chosen teams, with a deadline. | A case published at 02:10 appears in every targeted team's inbox within 10 s, with its deadline. |
| FR-04 | M | **Cadence** (default, confirm). Cases come in **waves tied to the launch windows**: when launch N's traction sheet is ready, its triggers are evaluated. Each wave gives a team **one required case** (due at the next launch close) and **at most two optional cases**. A team never has more than 3 open cases at once. Live-published cases (FR-03) don't count towards the limit. | Seeded run: after launch 1, each team has 1 required and ≤2 optional open cases. A 4th triggered case is queued, not shown. |
| FR-05 | M | **Inbox.** The team sees open, resolved and expired cases with status, required/optional, deadline and time left. | Inbox lists cases sorted by deadline. An expired required case shows as late. |
| FR-06 | M | **Resolution.** To resolve a case the team fills in: diagnosis (why it happened), evidence used (launches, surveys, interviews, stats), options considered (at least 2), chosen action and rationale, and optional product changes (FR-08). It can be done in a form or through the agent, which drafts it and asks for confirmation (001/FR-05). | Resolution saved with timestamp, evidence links, and a `late` flag after the deadline. Through the agent, nothing is saved before the team confirms. |
| FR-07 | S | **Personalised narrative.** A template's narrative can include the team's own numbers and zones (filled in from data, not invented). An optional LLM pass rewrites it in a more natural tone, cached by input hash. | Every number in a case's text matches the team's data. The same inputs give the same text. |
| FR-08 | M | **Product change.** A resolution can change form fields (price, fees or payment method, zones, channels, ICP, value proposition). Saving creates a new form version linked to the case and decision. The next launch uses it. | After a resolution that lowers the price, form v2 exists, the decision cites the case, and launch 2's traction sheet references form v2. |
| FR-09 | S | **Advisory assessment** of a resolution (agent, Sonnet), stored apart and shown only to jurors. | Same rules as 001/FR-07. |
| FR-10 | M | **Juror ruling** on a resolution (approved / needs work / rejected + comment), done after the night. Teams see rulings only after the event. | Ruling stored with juror ID and timestamp. |

### Market, expansion and interviews

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-11 | M | **Zones.** The form has a list of active zones (from a fixed list, for example CABA, GBA Norte, GBA Sur, GBA Oeste, La Plata, Córdoba, Rosario, Mendoza). The traction sheet and stats break results down by zone. | A launch with 2 zones shows per-zone reach, buyers and conversion. Depends on A-01. |
| FR-12 | S | **Expansion plan.** The team picks the next zone(s), states the hypothesis and what changes (channel, price, logistics). Adding a zone may trigger zone cases (FR-02). | Adding Córdoba records a decision and can fire the Córdoba case. |
| FR-13 | M | **Profile interviews.** The team picks a persona profile (a sample of personas matching filters, or an ICP persona) and asks from a closed question menu, past-behaviour and hypothetical (Mom Test). Answers come from persona attributes (hypothetical questions come back inflated, as in the propuesta). Capped per launch window (default 30 answers, confirm). | Same team, profile and question give the same answer. Over the cap, the request is refused with a clear message. |
| FR-14 | S | **Influencer approach.** The team browses fictional influencers (niche, followers, price from formula), picks an approach (collab, discount code, paid post, ambassador) and optionally writes a pitch, which is classified into closed categories. The influencer's reply (accept / decline / counter) is decided by deterministic fit rules and worded by the LLM. An accepted deal becomes a channel in the next launch. | Same inputs give the same reply. The price in the reply matches the formula. |

### Team web app (tabs)

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-15 | M | Team app with these tabs (Spanish copy): **Agente** (001 chat), **Casos** (FR-05, FR-06), **Producto** (form and its versions, FR-08), **Mercado** (zones, expansion, interviews: FR-11–FR-13), **Canales** (budget, influencers: FR-14), **Métricas** (traction per launch and zone, unit economics, buyer feedback, retros: FR-17, FR-23, FR-25), **Caja** (FR-26), **Decisiones** (tree and hypothesis board: FR-16, FR-22), **Demo** (FR-18), **Entregas** (001 checkpoints), **Resumen** (FR-19). The cash balance is visible in the header on every tab. | Every tab reachable on desktop and phone. Hiding a tab by config doesn't break the others. |
| FR-16 | M | **Decision tree.** Decisions shown as a tree, not only a list: case → options considered → chosen action → form version → next launch result. Superseded entries hang off what they replace. | For a seeded team, a case with 3 options shows the chosen branch linked to form v2 and launch 2. |
| FR-17 | S | **Unit economics.** CAC, LTV, LTV/CAC, gross margin after payment fees, per launch. A "what if" calculator for price and fees uses the engine's formulas and doesn't run a launch. | Changing fee % in the calculator changes margin and LTV with the same formula the engine uses. |
| FR-18 | M | **Demo (workspace).** The team keeps its startup's page: name, one-line pitch, description, logo, landing page link, deck upload (PDF, ≤ 20 MB), plus read-only cards pulled from the current form and market data. Edits are versioned. | Deck uploads and is viewable by jurors. Form fields shown match the current form version. |
| FR-19 | M | **Resumen.** The team sees its own summary: product versions, key decisions, case resolutions, traction. The jury sees the 001 team brief extended with cases and product versions, every claim cited (001/FR-13). | Brief cites `[case:…]` and `[form:vN]` as well as 001's citation types. |

### Learning loop and running the company

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-22 | S | **Hypothesis board.** The team lists its riskiest assumptions. Each has a status (open, validated, invalidated) and links to evidence (launch, survey, interview, case). A status change writes a decision (BR-03). | Marking a hypothesis invalidated with a launch link creates a decision citing that launch. CP1's "riskiest hypothesis" can point to a board entry. |
| FR-23 | S | **Launch retro.** After each traction sheet, the team fills three fields: what we expected, what happened, what we change. Optional, but the inbox reminds them once. | Retro stored per launch and shown in the timeline and team brief. |
| FR-24 | S | **Chained cases.** A trigger can depend on an earlier resolution ("case X resolved with option Y") combined with later engine data, so decisions come back with consequences. | Seeded team lowers price in case A; after the next launch, the margin case B fires for that team only. |
| FR-25 | S | **Buyer feedback.** After each launch, 3–6 short reviews or complaints from buyers and from reached non-buyers. Content comes from the engine's reasons for each persona (price vs income, channel, affinity); the LLM only words it, cached. | Same launch gives the same feedback. Every complaint maps to an engine reason code. |
| FR-26 | M | **Cash and runway.** Every team starts with the same cash (BR-10). Paid actions deduct from it through the ledger (BR-11). Revenue from each launch (buyers × price − payment fees) is added back (default, confirm). The Caja tab shows balance, ledger, spend by category and runway (cash ÷ average spend per launch). | Two teams start with equal balances. A launch with a USD 3,000 budget leaves the ledger with a −3,000 entry citing the launch. A launch over the balance is refused. |
| FR-27 | S | **Investor practice.** An optional case template opening at 04:30: three hard investor questions built from the team's own data (CAC, runway, why this zone). Delivered through the case library (FR-01), not a separate feature. | The template exists in the library and fires at 04:30 with the team's numbers filled in. |
| FR-28 | S | **Test team.** A scripted team that plays a full night (form, three launches, case resolutions, interviews, workspace) against the real service with the fake LLM. Used for the dry run, trigger tests and seeded jury views. | `make seed-demo-team` (or equivalent) produces a team whose timeline has every event type, and the trigger test suite runs against it. |

### Jury and organizer

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-20 | M | Jury views: per team, case inbox with resolutions, product version history (diff between versions), decision tree, workspace (Demo), and the 001 timeline including case events. | Juror opens a team and sees all of the above. A team credential gets 403. |
| FR-21 | M | Organizer view: case library, publish a case (FR-03), which cases fired for which team and why (trigger + data). | For each fired case, the trigger and the values that met it are shown. |

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Visual design | Minimal, calm look in the spirit of anthropic.com, built on **shadcn/ui with our own theme** (not shadcn defaults). Rounded corners (one radius scale). Small palette: neutrals plus one accent, plus success/warning/danger used only for status. No gradients, blur, glassmorphism, glow or decorative animation. Motion only for state changes, ≤ 150 ms. Body text ≥ 16 px, nothing below 14 px. WCAG AA contrast. |
| NFR-02 | M | Mobile | Every team tab usable on a 375 px phone (001/NFR-10). |
| NFR-03 | M | Determinism | Triggers, interview answers and influencer replies are reproducible from their inputs (BR-02, BR-05). LLM wording is cached by input hash (001/BR-07). |
| NFR-04 | M | Cost | Case wording, interviews and influencer replies use Haiku 5.5 and are cached. The added Bedrock cost for the event stays under USD 5 (estimate in design), inside the 001/NFR-07 cap of USD 100. Deck storage on S3 with a lifecycle rule. |
| NFR-05 | M | Availability | If the LLM is off, cases still fire and can be resolved by form, using the template text without the LLM rewrite. Interviews fall back to plain templated answers. |
| NFR-06 | M | Injection | Resolution text, pitches and workspace content are data, never instructions, in every prompt (001/NFR-06). Uploaded decks are not fed to the LLM in this spec. |
| NFR-07 | M | Latency | A live-published case reaches teams within 10 s. A tab loads in under 2 s on the event Wi-Fi. |
| NFR-08 | M | Localization | All UI copy, cases and replies in Rioplatense Spanish with voseo. |

## 6. Constraints (C)

| ID | Constraint |
| --- | --- |
| C-01 | Next.js app (Amplify Hosting) with shadcn/ui and Tailwind, calling the Python service. Next.js never talks to the database directly (001 design). |
| C-02 | Uriel builds both the agent (001) and this front end. Must not block the engine's critical path. |
| C-03 | Same calendar and USD 100 total AWS cap as 001. |
| C-04 | Engine-side changes (zones, payment fees, per-zone results) need fronts 1–2 to agree, because they change the A2 schema. |

## 7. Assumptions (A)

| ID | Assumption |
| --- | --- |
| A-01 | Personas get a `zone` attribute and the engine reports results per zone. Without it, zone and expansion cases (FR-02, FR-11, FR-12) can only be triggered by time and judged on reasoning. |
| A-02 | The form gets a payment-method or fee field (e.g. card fee %) that the engine subtracts in unit economics. Without it, the fee case is reasoning-only. |
| A-03 | The organizers (with LLM help) write about 10–15 case templates before the dry run, reviewed by a person. |
| A-05 | The engine (or the platform around it) can charge a launch's budget to the team's cash and report revenue per launch. Spend checks happen in the platform routers before the engine runs. |
| A-04 | Jurors rule on case resolutions in the morning, before or during pitch preparation (05:45–06:00 window as in 001/OQ-02, or after the pitch). |

## 8. Open questions (OQ)

| ID | Question | Default / resolution | Blocks |
| --- | --- | --- | --- |
| OQ-01 | Do fronts 1–2 accept zones and payment fees in the engine and A2 schema? | **Blocking for FR-11.** Ask Bernardo/Tommy. Fallback: zones as a form attribute only, cases time-triggered. | FR-02, FR-11, FR-12, FR-17 |
| OQ-02 | Who builds the front end? | Uriel (answered 2026-12-02). | C-02 |
| OQ-03 | Expansion outside Argentina? | No. Zones inside Argentina only (answered 2026-12-02). | BR-07 |
| OQ-04 | Where do cases come from? | Templates (LLM-drafted, human-reviewed) plus live cases written by jurors/organizers during the event (answered 2026-12-02). | FR-01, FR-03 |
| OQ-05 | Who rules on resolutions, and when? | A juror, after the night (answered 2026-12-02). | FR-10 |
| OQ-06 | Cadence? | Waves per launch window, 1 required + ≤2 optional, max 3 open (default, confirm). | FR-04 |
| OQ-07 | Interview cap per launch window? | 30 answers per window (default, confirm). | FR-13 |
| OQ-08 | Do teams see juror rulings on cases during the night? | No, only after the event (default, confirm). | FR-10 |
| OQ-10 | Starting cash and whether launch revenue goes back to cash? | USD 10,000 each; revenue (after payment fees) goes back to cash (default, confirm). Calibrate with the engine so three launches can't all be maxed out. | BR-10, FR-26 |
| OQ-09 | Do case rulings feed the score? | Evidence for "Validación y aprendizaje" and "Modelo de negocio", not a separate score, like 001/OQ-05 (default, confirm). | FR-10 |

## 9. Out of scope (W)

- Free chat with personas or influencers.
- Markets outside Argentina.
- The LLM deciding whether a resolution "works" (BR-01).
- Reading uploaded decks with the LLM.
- Teams seeing other teams' cases or resolutions.
- Market news: organizer events that change engine parameters for everyone (considered 2026-12-02, not relevant now).
- Leaderboards between teams, points or badges.

## 10. Changelog

- 2026-12-02: added FR-22–FR-28 (hypothesis board, retro, chained cases, buyer feedback, cash and runway, investor practice, test team), BR-10–BR-11, A-05, OQ-10. Market news moved to out of scope. Approved.
- 2026-12-02: first draft from grill round 1 (answers to OQ-02–05). Cadence, interview cap and ruling visibility are defaults to confirm.
