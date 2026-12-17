# 002 — Startup cases and team workspace: requirements

Status: **approved 2026-12-02, rev 3 built on main** (PR #3, PR #44; OQ-01 resolved by the 003 engine; open items listed in the 2026-12-15 changelog entry) · Owner: Uriel · Target: same calendar as 001 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec)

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
| BR-12 | The **event schedule** (FR-30) is the single source of truth for every time in the night: stages, checkpoint deadlines, launch closes and case deadlines tied to them. Staff can change it during the event. Times come from the real event clock (Buenos Aires); there is no virtual or in-game time. |
| BR-13 | Lab progression (FR-29) shows how complete a team's startup is. It is never a score, never ranked against other teams, and never feeds the jury's evaluation (ADR-0004). |
| BR-14 | Staff messages (FR-32) are one-way: from staff to teams. They carry no data from other teams (BR-09) and never change a team's product, cash or cases. |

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
| FR-14 | S | **Influencer approach.** The team browses fictional influencers (niche, followers, price from formula), picks an approach (collab, discount code, paid post, ambassador) and optionally writes a pitch, which is classified into closed categories. The influencer's reply (accept / decline / counter) is decided by deterministic fit rules and worded by the LLM. An accepted deal becomes a channel in the next launch. | Same inputs give the same reply. The price in the reply matches the formula. A counter is accepted by the team with one click, and the deal's price applies in the next launch that includes the influencer. |

### Team web app (tabs)

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-15 | M | Team app with **horizontal tabs** (Spanish copy), revised 2026-12-02 so a team isn't overwhelmed in a few hours: **Lab** (home: startup blueprint and progression, FR-29), **Casos** (FR-05, FR-06, FR-33), **Mercado** (traction, zones, channels, unit economics, interviews, influencers, retros, as charts: FR-11–FR-14, FR-17, FR-23, FR-25), **Caja** (FR-26, as a balance and spend chart), **Decisiones** (tree and hypothesis board: FR-16, FR-22), **Pitch** (workspace, checkpoint deliverables and summary: FR-18, FR-19, 001 checkpoints). The agent (001 chat) is a drawer that opens from any tab, not a tab. A fixed **event bar** on every tab shows the current stage, the countdown to the next checkpoint, and the cash balance (FR-31). Data views use charts and visual layouts first; cards only where an item needs its own box. | Every tab and the agent drawer reachable on desktop and phone. Hiding a tab by config doesn't break the others. Traction by zone, traction by channel and cash over time each render as a chart. |
| FR-16 | M | **Decision tree.** Decisions shown as a tree, not only a list: case → options considered → chosen action → form version → next launch result. Superseded entries hang off what they replace. | For a seeded team, a case with 3 options shows the chosen branch linked to form v2 and launch 2. |
| FR-17 | S | **Unit economics.** CAC, LTV, LTV/CAC, gross margin after payment fees, per launch. A "what if" calculator for price uses the engine's margin formula with the fixed config card fee and variable cost (teams don't enter them since #80) and doesn't run a launch. | Changing the price in the calculator changes margin and payback with the same formula the engine uses; no input edits the card fee. |
| FR-18 | M | **Demo (workspace).** The team keeps its startup's page: name, one-line pitch, description, logo, landing page link, deck upload (PDF, ≤ 20 MB), plus read-only cards pulled from the current form and market data. Edits are versioned. | Deck uploads and is viewable by jurors. Form fields shown match the current form version. |
| FR-19 | M | **Resumen.** The team sees its own summary: product versions, key decisions, case resolutions, traction. The jury sees the 001 team brief extended with cases and product versions, every claim cited (001/FR-13). | Brief cites `[case:…]` and `[form:vN]` as well as 001's citation types. |
| FR-29 | M | **Lab canvas and progression** (rev 3). The Lab tab is an open canvas, not a form: the team writes its startup as a page (name, problem, who it's for, why they'd choose it, free notes), edited in place. The few values the engine needs (price, pricing model, card fee, variable cost, zones, channels) are inline values inside sentences, edited where they appear. Empty parts show as prompts in the text, and the team sees how much of its startup is written. There are no locked areas (rev 3 drops the unlocks; OQ-12 closed). | A new team sees an empty page with prompts. Writing the problem and leaving the field saves it as a new form version. Editing the price inline changes `price_usd`. Free notes are saved and don't change the form. |
| FR-34 | M | **Open decision log** (rev 3). Recording a decision is writing it: one free-text entry ("what we decided and why"), with optional alternatives and evidence added inline. No decision type to pick: the kind is `other` unless the entry came from a case, a hypothesis or a product change; classification by LLM may come later (OQ-14). The Decisiones tab reads as a journal in time order, with case decisions showing what they led to (product version, next launch). | Typing a decision and pressing the save shortcut records it with the text as summary and rationale. The journal shows it at the top. A case decision shows its chosen option and the product version it created. |
| FR-33 | M | **Cases as incidents.** A case arrives as an incident with a sender (for example the payment processor, a co-founder, an investor, a regulator), a countdown to its deadline, and an exhibit built from the team's own data (a chart or table of the numbers that triggered it, FR-07). Resolving is a stepped flow: diagnose → options → decide → impact. The impact step previews what changes (product fields, cash) before the team confirms; nothing is saved until then. | The zone case shows a per-zone conversion chart with the team's numbers. The impact step for a resolution that adds a zone shows the new form fields and the cash charge before saving. |

### Learning loop and running the company

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-22 | S | **Hypotheses** (rev 3). The team writes what it still doesn't know as plain sentences, one per line. Each has a status (to test, held up, didn't hold up) and links to evidence (launch, survey, interview, case). One can be marked as the **main bet**: the assumption the business depends on most (this is what CP1 calls "la hipótesis más riesgosa"). A status change writes a decision (BR-03). | Writing a sentence and pressing Enter adds a hypothesis. Marking one as didn't hold up with a launch link creates a decision citing that launch. Only one hypothesis is the main bet at a time. |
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

### Event schedule and staff messages

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-30 | M | **Editable event schedule.** Organizers maintain the night's schedule: an ordered list of items, each with a kind (stage, checkpoint, launch close, mini event such as dinner or a mentor round, pitch), a title in Spanish, a start time and an optional end time. Organizers can add, move or remove items during the event without a redeploy. Checkpoint deadlines (001/FR-06) and case deadlines tied to a launch close (FR-04) follow the schedule. Every change is kept, with who made it and when. Until staff set it, the schedule starts from the run of show in the propuesta (default, confirm). | An organizer moves the launch 1 close from 22:30 to 23:00: within 10 s every team's event bar and the checkpoint 1 deadline show 23:00, and a case due at that close shows the new deadline. The previous schedule is still in the history. A team or mentor credential can't edit it (403). |
| FR-31 | M | **Event timeline and clock.** Teams always see where they are in the night: a timeline of the schedule (FR-30) with a marker at the current time, the current stage, and a countdown to the next checkpoint or launch close. The countdown is visible on every tab (event bar, FR-15) and changes emphasis in the last 15 minutes. | At 22:10 with the launch 1 close at 22:30, every tab shows "20 min" to the launch 1 close and the current stage. After 22:30 the marker moves past it and the countdown targets the next item. |
| FR-32 | M | **Staff messages.** Organizers, mentors and jurors can send a message to all teams or to chosen teams: a short text in Spanish, a level (info or urgent), and an optional link to a tab or case. Teams see a new message within 10 s as a banner or notification, and can reread past messages. Organizers can see every message sent and withdraw one. | A mentor sends "Cena en 10 minutos" to all teams: every team sees it within 10 s. An urgent message to one team shows only to that team (BR-09). A team credential can't send (403). A withdrawn message disappears from teams' views. |

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Visual design | Revised 2026-12-02 (rev 3). **Dark mode first, neutral palette**: near-black background (`#0d0d0d`), greys for surfaces and borders, white for text and primary actions. Tech Trek yellow (`#eec416`) is a brand mark only (logo, the "now" marker), never for buttons, fills or large areas. Type: Space Grotesk for the interface, JetBrains Mono for numbers, timers and codes. Professional and calm; state is shown with weight, contrast and small markers, not colour floods. Built on **shadcn/ui with our own theme**. Success/warning/danger used sparingly, only for status. Motion for state changes, ≤ 300 ms, none under reduced motion. No glassmorphism or decorative blur. Body text ≥ 16 px, nothing below 14 px. WCAG AA contrast. |
| NFR-02 | M | Mobile | Every team tab usable on a 375 px phone (001/NFR-10). |
| NFR-03 | M | Determinism | Triggers, interview answers and influencer replies are reproducible from their inputs (BR-02, BR-05). LLM wording is cached by input hash (001/BR-07). |
| NFR-04 | M | Cost | Case wording, interviews and influencer replies use Haiku 5.5 and are cached. The added Bedrock cost for the event stays under USD 5 (estimate in design), inside the 001/NFR-07 cap of USD 100. Deck storage on S3 with a lifecycle rule. |
| NFR-05 | M | Availability | If the LLM is off, cases still fire and can be resolved by form, using the template text without the LLM rewrite. Interviews fall back to plain templated answers. |
| NFR-06 | M | Injection | Resolution text, pitches and workspace content are data, never instructions, in every prompt (001/NFR-06). Uploaded decks are not fed to the LLM in this spec. |
| NFR-07 | M | Latency | A live-published case, a schedule change and a staff message reach teams within 10 s. A tab loads in under 2 s on the event Wi-Fi. |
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
| OQ-01 | Do fronts 1–2 accept zones and payment fees in the engine and A2 schema? | **Blocking for FR-11.** Ask Bernardo/Uriel. Fallback: zones as a form attribute only, cases time-triggered. | FR-02, FR-11, FR-12, FR-17 |
| OQ-02 | Who builds the front end? | Uriel (answered 2026-12-02). | C-02 |
| OQ-03 | Expansion outside Argentina? | No. Zones inside Argentina only (answered 2026-12-02). | BR-07 |
| OQ-04 | Where do cases come from? | Templates (LLM-drafted, human-reviewed) plus live cases written by jurors/organizers during the event (answered 2026-12-02). | FR-01, FR-03 |
| OQ-05 | Who rules on resolutions, and when? | A juror, after the night (answered 2026-12-02). | FR-10 |
| OQ-06 | Cadence? | Waves per launch window, 1 required + ≤2 optional, max 3 open (default, confirm). | FR-04 |
| OQ-07 | Interview cap per launch window? | 30 answers per window (default, confirm). | FR-13 |
| OQ-08 | Do teams see juror rulings on cases during the night? | No, only after the event (default, confirm). | FR-10 |
| OQ-10 | Starting cash and whether launch revenue goes back to cash? | USD 10,000 each; revenue (after payment fees) goes back to cash (default, confirm). Calibrate with the engine so three launches can't all be maxed out. | BR-10, FR-26 |
| OQ-09 | Do case rulings feed the score? | Evidence for "Validación y aprendizaje" and "Modelo de negocio", not a separate score, like 001/OQ-05 (default, confirm). | FR-10 |
| OQ-11 | What is the night's schedule (stages, checkpoints, mini events)? | Not defined yet; the team will set it up during preparation and may change it live (answered 2026-12-02). Not blocking: FR-30 makes it editable, and it starts from the propuesta's run of show. | FR-30, FR-31 |
| OQ-12 | Which areas unlock when in the Lab (FR-29)? | None: rev 3 drops unlocks, the canvas is open from the start (answered 2026-12-02). | FR-29 |
| OQ-14 | Free text first, structure later: may an LLM turn the team's canvas text into form fields (price, zones, channels) that the engine uses? | Default (confirm): the engine's inputs stay explicit inline values the team sets. An LLM may later **suggest** structured values or classify decisions, and the team confirms each suggestion (001/FR-05 confirm pattern), so the engine never runs on an unconfirmed LLM reading (ADR-0001, BR-02). | FR-29, FR-34 |
| OQ-13 | Which staff roles can send messages? | Organizers, mentors and jurors (answered 2026-12-02: "staff, mentors etc"). Only organizers withdraw (default, confirm). | FR-32 |

## 9. Out of scope (W)

- Free chat with personas or influencers.
- Markets outside Argentina.
- The LLM deciding whether a resolution "works" (BR-01).
- Reading uploaded decks with the LLM.
- Teams seeing other teams' cases or resolutions.
- Market news: organizer events that change engine parameters for everyone (considered 2026-12-02, not relevant now).
- Leaderboards between teams, points or badges. Lab progression (FR-29) is completeness of a team's own startup, not points (BR-13).
- Virtual or in-game time (simulated days or months). The night runs on the real clock (BR-12).
- Teams replying to staff messages or messaging each other.
- Light mode. The app is dark only for the event.

## 10. Changelog

- 2026-12-17: synced with `main`. The items left open on 15 Dec are built: FR-07 (#94, PR #113), FR-09 (#90, PR #118), FR-10 (#87, PR #98), FR-14 (#91, PR #115), FR-16 (#88, PR #114), FR-17 what-if, price only (#92, PR #108), FR-19 (#89, PR #97), FR-25 (#93, PR #99).
- 2026-12-17: FR-09 built (issue #90): strengths, gaps and rationale for jurors only, labelled "Sugerencia de IA". Not shown to teams, before or after the event.
- 2026-12-05: headcount corrected to 10 teams of 3 (30–40 participants), not the 6 teams 001 assumed — see [003](../003-event-dynamic-v2/requirements.md) BR-01. No numeric assumption in this spec depended on the team count.
- 2026-12-02 (rev 3): after reviewing the rev 2 prototype. NFR-01: neutral palette, yellow as brand mark only. FR-29 becomes an open canvas with inline values and no unlocks (OQ-12 closed). FR-22 rewritten in plain terms ("main bet" instead of "la más riesgosa"). Added FR-34 (open decision log) and OQ-14 (LLM extraction from free text, default: suggestions the team confirms). The agent stays a drawer but is no longer a highlighted action.

- 2026-12-02 (rev 2): redesign after the first local review. NFR-01 rewritten (dark, Tech Trek yellow, Space Grotesk + JetBrains Mono, game-like lab, motion ≤ 300 ms). FR-15 changed to horizontal tabs (Lab, Casos, Mercado, Caja, Decisiones, Pitch), the agent as a drawer, and a fixed event bar. Added FR-29 (lab progression), FR-30 (editable event schedule), FR-31 (event timeline and clock), FR-32 (staff messages), FR-33 (cases as incidents), BR-12–BR-14, OQ-11–OQ-13; NFR-07 extended. **Contradicts the propuesta and 001/BR-05**, which fix the run of show (22:30, 01:30, 04:30): those times become the starting schedule, and staff can change them live (FR-30), because the schedule isn't defined yet and may change during the night.
- 2026-12-02: added FR-22–FR-28 (hypothesis board, retro, chained cases, buyer feedback, cash and runway, investor practice, test team), BR-10–BR-11, A-05, OQ-10. Market news moved to out of scope. Approved.
- 2026-12-02: first draft from grill round 1 (answers to OQ-02–05). Cadence, interview cap and ruling visibility are defaults to confirm.
- 2026-12-15: synced with `main` (PR #3, PR #6, PR #44, PR #48, PR #67). Rev 2 and rev 3 were reviewed and built, so "under review" is closed. OQ-01 and A-01 are resolved: personas carry a zone and the engine reports results per zone (003 FR-17). Built and found on main: FR-01 to FR-06, FR-08, FR-11, FR-13 (interviews, PR #48), FR-15, FR-18, FR-21 to FR-24, FR-26 to FR-34 (tests `test_002_*`, tabs under `web/app/equipo`, `config/cases.yaml`, `make seed-demo`). FR-12 is partial: zones are a form field and `zone_added` cases fire, but there is no separate expansion plan. FR-20 is built for the case inbox, form versions and workspace (`GET /jury/teams/{id}/company`, `/deck`). Still open, none of them tracked in an issue yet: FR-09 and FR-10 (the `case_ruling` table exists, no router or screen uses it), FR-14 (influencers are launch channels, there is no approach, pitch or reply), FR-16 (the Decisiones tab is a journal, no tree view), FR-17 (CAC, LTV and margin show in Métricas, no what-if calculator), FR-25 (the engine returns reason codes, no buyer review texts), FR-07 (numbers are filled from data, no LLM rewrite), FR-19 (the brief cites launches and surveys, not `[case:...]` or `[form:vN]`). Dropped by 004 FR-10: the agent path in FR-06 ("or through the agent"), since teams no longer chat. FR-28 is built but the demo team's `zona-fria` case no longer fires (#70).
