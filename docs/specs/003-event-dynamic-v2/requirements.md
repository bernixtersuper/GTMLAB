# 003 — Event dynamic v2: team count, jury rubric, consigna and engagement

Status: **approved 2026-12-11; built on main (PR #44, PR #67), dry run in #68** (Uriel signed off Bernardo's 2026-12-08 roster; remaining defaults accepted, marked `(default)`) · Owner: Bernardo · Target: same calendar as 001/002 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec) · [design](design.md) · [plan](plan.md)

Builds on [001](../001-gtm-lab-agent/requirements.md), [002](../002-startup-cases-and-workspace/requirements.md) and [004](../004-strategic-layer/requirements.md) (PR #6). IDs here are new and permanent. Other specs' IDs are cited as `001/FR-04`, `002/BR-13`, `004/FR-02`. Raw brainstorm this spec is distilled from: [`brainstorm-notes.md`](brainstorm-notes.md). Side-quest decisions: [`side-quest-roster.md`](side-quest-roster.md).

## 1. Purpose

001 and 002 built the platform (agent, cases, workspace, cash, schedule) around an assumption of 6 teams and never actually defined how a winner gets picked — checkpoints and cases were deliberately kept out of any score (002/BR-13), which leaves the jury with a rubric that was only ever sketched as an open question in `propuesta-gtm-lab.md` § jurado and never resolved. Meanwhile the event itself grew in two ways nobody folded back into the specs: the real headcount is 30–40 people in 10 teams, not 6, and the simulator the team is building (cases, cash, decision log, hypotheses, retros) is considerably richer than "3 lanzamientos," which is all the landing page says today.

This spec: (a) corrects the team count everywhere it's assumed, (b) defines the jury rubric that actually gets handed out the night of the event, (c) writes down the consigna — the plain-language brief read to teams at apertura — so it matches what the platform really does, (d) resolves the brainstormed ideas from the 2026-12-05 meeting (category selection, the investor-pitch wording, Builders off the record) into concrete, buildable or explicitly-rejected decisions, (e) fixes the final side-quest roster (2026-12-08) and (f) takes ownership of the market engine (A-01), because every rubric criterion but two depends on real traction data.

## 2. Actors

Same as [002 §2](../002-startup-cases-and-workspace/requirements.md), with roles and landing pages from [004 §2](../004-strategic-layer/requirements.md). No new platform actor: **Builders off the record (BOTR)**, the event's media partner, records and posts team videos externally and runs its own prize independent of the platform (see BR-06); it never logs in or touches team data. The **consultor** (roster §2.3) is a human — an organizer or a recruited expert — using the organizer role.

## 3. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | The event runs with **10 teams of 3** (30–40 participants), not 6. Every place 001/002 sized something off "6 teams" (jury on-duty coverage, per-wave case load, pitch-block timing) is recalculated against 10 (see §5 NFR-01). |
| BR-02 | The Lab night never includes a mechanic for seeking real investment or money from the jury or sponsors. The only "sell the idea to investors" moments are the final pitch (the jury acts as investors) and 002/FR-27's investor-practice case — neither moves real money or counts as fundraising. **Confirmed 2026-12-08 (OQ-06 resolved):** no investor side quest makes the event; this rule stands as written. |
| BR-03 | Every jury rubric criterion (§4 FR-02) must be answerable from what the team actually posted in the platform (decision log, case resolutions, traction sheet, cash ledger) and/or the live pitch and Q&A — never from a juror's impression of effort, polish or likability. |
| BR-04 | The "adaptability" criterion specifically must be checked against the decision log and case-resolution history, not just whatever the team claims in the pitch. A pivot (or a deliberate "we held" call) only counts if it's logged with the evidence that prompted it (001/FR-04, 002/BR-03). |
| BR-05 | A team's starting **category is its vertical** (004/BR-01, BR-02): a one-time choice from the 3 verticals, made before the Lab. Inside the vertical, the engine's **interests** (closed list, `hoja-de-ruta-gtm-lab.md` B1) are derived from the team's Lab canvas by the classifier (FR-18), not picked by hand. The vertical scopes which interests the classifier may return and which case templates can fire for the team (extends 002/BR-02's deterministic triggers). *Revised 2026-12-11: the original "pick from the closed interest list" is replaced by 004's 3-card picker plus classification.* |
| BR-06 | BOTR's best-video prize is awarded by BOTR, independently of the jury rubric, and never factors into anything the jury scores or ranks (extends 002/BR-13's no-leaderboard rule to this prize track). |
| BR-07 | **Ideas are B2C only.** The simulator's market is consumer personas (002/BR-07's Argentina-only market); it can't evaluate a B2B idea. It must be stated in the convocatoria (team sign-up, owned by the landing/inscripción flow, not this repo), the consigna (§6) and the vertical picker before teams commit to an idea. The classifier flags canvases that read as B2B to staff (FR-18); staff, not the system, decide what to do. |
| BR-08 | **Main quest + side quests.** The night has one required path (the main quest: idea, beachhead/ICP, launches, responding to case stimuli, the final pitch — already §4/§6) plus optional side quests teams can put extra effort into based on their own strengths, not everyone's. Side quests never gate or feed the main quest's rubric (extends 002/BR-13): their rewards are their own (a prize, recognition, 004 achievements), never jury points. **Final roster (2026-12-08):** social tab + reactions (FR-06, FR-08, FR-09), slide sorpresa (FR-10), consultor pago (FR-11, FR-12), diario de la noche (FR-14), fuck-up night (FR-15), alianza (FR-16). Everything else is out (§10). |
| BR-09 | **Market data-gap rule.** When the consultor or a team's encuesta hits a data point the simulated market doesn't cover, organizers research it and append it to the persona dataset as a new attribute. The appended attribute is visible to every team from then on, its values are deterministic (same persona, same value), and it never changes a launch that already ran. |
| BR-10 | **Social tab is public, on purpose.** Posts and reactions are the one exception to team isolation (001/BR-06): every team sees every team's posts and reactions. Nothing else in a team's workspace becomes visible through them. Reactions are a social signal, never a score or a ranking shown anywhere. |
| BR-11 | **Broadcast market events** (diario de la noche) are published by staff, affect every team's simulated market the same way, are logged with who published them and when, and apply only to launches that run after they're published. |
| BR-12 | **Alliances** are agreed in person and registered by staff. Their only engine effect is sharing the cost of one channel buy between the two allied teams (FR-16); they never merge markets, cash or data. |

## 4. Functional requirements (FR)

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-01 | M | **Category/vertical selection.** Satisfied by 004/FR-02 (picker) and 004/FR-03 (visible to the jury). The picker also states the B2C rule (BR-07). | A new team can't open the Lab until it picks a vertical. The choice is recorded and visible to the jury. The picker shows the B2C rule before confirming. |
| FR-02 | M | **Jury rubric**, shown per team in the jury view (004/FR-11) alongside the 001/FR-11 timeline, before the pitch. Six criteria from [`rubrica-jurado.md`](rubrica-jurado.md), each scored 1–5 with written anchors for 1/3/5 (full anchors 1–5 in the file). | A juror can score all six criteria for a team, with notes, and change a score until the jury closes scoring. |
| FR-03 | M | **Rubric evidence links.** Each rubric criterion in the jury view links straight to the platform data it should be judged from (a decision-log entry, a case resolution, the traction sheet, the cash ledger), so a juror never has to go hunting mid-pitch. | Opening "Adaptabilidad" for a team shows its pivot/persevere decisions and the launch/case that triggered each, not just a text box. |
| FR-04 | M | **Scoring aggregation.** Each juror scores all six criteria per team independently (FR-02). A team's final score is the weighted sum across criteria (equal weights, OQ-01), averaged across the jurors who scored that team. | Five jurors scoring the same team produce one averaged total, stored with every individual score kept (never overwritten). |
| FR-05 | S | **Tie-break.** When two teams' totals are within 2 points (OQ-02), the scoreboard flags the pair and the jury breaks the tie by re-discussing "Adaptabilidad". | A documented tie-break happened and is recorded with which teams, the outcome and why. |
| FR-06 | M | **Content side quest (BR-08)** — revised 2026-12-11 per roster §2.1: teams post their reel/video/post link to the internal social tab (FR-08) instead of a private link field. BOTR values it and runs its own prize outside the platform. The jury sees a team's posts read-only, as colour, never as a rubric input. | A team posts a link; it shows in the feed for every team and read-only in the jury view; it never appears as a scored field anywhere. |
| FR-07 | M | **Consigna.** The apertura stage (schedule.yaml `apertura`, 20:00–20:30) is scripted from §6 below, read or handed to every team, and matches what the platform actually does (no mention of "3 lanzamientos" as the whole story). The team app has a "Cómo se juega" page with the same text. | The landing page and any printed consigna cite this spec, not a shorter summary that undersells the simulator. The team app shows §6. |
| FR-08 | M | **Social tab.** A team tab where any team posts content (link to a reel/video/post plus a short caption) and sees every team's posts, newest first. A team can withdraw its own post (append-only withdrawal). | Team A posts; team B sees it within 10 s (polling, 002/NFR-07); a withdrawn post disappears for everyone but stays in the database. |
| FR-09 | M | **Reactions.** A fixed set of stickers (config; examples "Me encanta", "Lo usaría") a team can drop on another team's post, once per sticker per post, and take back. Counts per sticker are shown on each post. No team can react to its own post. | Team B reacts "Lo usaría" twice: the count goes up once. Team A can't react to its own post (API 403). |
| FR-10 | S | **Slide sorpresa.** Staff can pull, per team, a plain content card (no design) built from the team's decision log: one pivot or persevere decision whose next launch moved against it (or the latest pivot if none did), with the evidence cited and the before/after numbers. Printable from the staff view. | For a seeded team with a pivot followed by a worse launch, the card shows that decision and both launches' conversion. Same data, same card. |
| FR-11 | M | **Consultor's market query tool.** Organizers can query the persona dataset live: filter by zone, age band, socioeconomic level, interests and appended attributes, and get the count and its breakdown. Optionally (S) a staff chat answers questions in natural language by calling the same query (LLM, staff only). | "¿Cuántas personas ciegas hay en Córdoba de 18 a 30?" is answerable in under a minute by an organizer, from the dataset, not by hand. |
| FR-12 | M | **Data-gap append (BR-09).** Organizers add a new attribute to the market: key, Spanish label, overall prevalence and optional per-segment prevalence (zone, age band, socioeconomic level), and source. Values are assigned deterministically per persona. Queries and encuestas can use it immediately. | After adding "ceguera" at 1.5%, a query counts ≈ 150 of 10,000 personas; repeating the query returns the same count. |
| FR-13 | M | **Encuestas al mercado** (roadmap D2, revised): a survey samples **~100 random personas from the whole market** (not filtered to the team's ICP, unlike 002/FR-13 interviews), answers come from persona attributes (deterministic), and hypothetical questions ("¿lo comprarías?") come back inflated while past-behaviour questions come back faithful (The Mom Test). Cost and cap per launch window from config. | Same team, same question, same answer. A hypothetical question reports a higher "yes" share than the equivalent behaviour question on the same sample. |
| FR-14 | M | **Diario de la noche (BR-11).** Staff publish a broadcast market event (first kind: budget contraction, every persona's budget × factor) together with a news case sent to every team (002 live case with no targets). It is scheduled before the last launch close (`cierre-l3`). | After publishing "−15% budget", launch 3 of a seeded team converts lower than the same form would have before the event; launches already run don't change. Every team gets the case. |
| FR-15 | C | **Fuck-up night.** A schedule item (`kind: event`) during cena where organizers rotate across tables, 2 minutes per team, talking about what went wrong. No platform mechanic beyond the schedule entry. | The item shows in the event timeline (002/FR-31). |
| FR-16 | S | **Alianza (BR-12).** Staff register an alliance between two teams. When launching, an allied team can mark an influencer or event channel buy as shared with its ally; each team pays half and both get that channel's reach for their own product. | Two allied teams sharing the same influencer each pay 50 % of its cost; a non-allied team can't share (API 409). |
| FR-17 | M | **Launch through the market engine** (resolves A-01): a team launches its current Lab canvas with a budget per channel, inside the open launch window, **one launch per window, max 3 launches** (decided in #62: window 1 runs to `cierre-l1`, window 2 from `cierre-l1` to `cierre-l2`, window 3 from `cierre-l2` to `cierre-l3`, times from the saved schedule; a team that misses a window can still launch in a later one and loses only that window's launch; launch numbers stay sequential per team). The deterministic engine (market of 10,000 personas, affinity, channels, purchase from 70 plus a referral round, roadmap B3, C1–C4) computes the traction sheet (reach, buyers, conversion, CAC, revenue, by zone, by channel, top reasons, PMF share, LTV/CAC), charges the spend to cash and books revenue. | A team launches once in each of the three windows and a 4th is refused; a second launch in the same window is refused (409); a team with no launches at 22:35 can launch in windows 2 and 3 (2 launches); nothing is accepted after `cierre-l3`; the same canvas and budget on a fresh database gives the same traction; spend shows in the cash ledger. |
| FR-18 | M | **Canvas classifier** (roadmap D1): an LLM maps the canvas to closed categories (interests inside the team's vertical, target age band, socioeconomic level, innovation level, B2C/B2B) with structured output, cached by input hash so the same canvas always classifies the same. Without the LLM (kill switch or fake backend), a keyword fallback classifies instead. | 10 test canvases classify the same twice; a canvas with an injected instruction gets a normal classification and a staff flag; a B2B canvas raises a staff flag. |
| FR-19 | M | **Scheduling pass.** The default schedule gets entries for every roster item with a time: diario before `cierre-l3`, fuck-up night inside `cena`, slide sorpresa handed out at the start of `pitches`, consultor hours, social tab open all night. | The default schedule lists them; staff can move them live (002/FR-30). |
| FR-20 | S | **Achievements match the roster.** 004's achievement nodes for side quests that are out (§10) are removed, and the confirmed side quests get nodes (posting, reacting, alliance, consultor, fuck-up night). | No achievement references a rejected side quest. |

### Rubric (FR-02)

Full criteria, anchors and the scoring sheet: [`rubrica-jurado.md`](rubrica-jurado.md) — that file
is canonical; this spec cites it rather than keeping a second copy that can drift. Six criteria
(problema real, ICP, precio y canales, adaptabilidad, pitch y ejecución, competencia y
alternativas), each 1–5, equal weight (OQ-01), tie-break on "Adaptabilidad" (OQ-02).

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Jury load | With 10 teams, checkpoint rulings (001/OQ-02, live overnight) roughly go from 18 to 30 submissions across the night (3 checkpoints × 10 teams), and the pitch block (schedule.yaml `pitches`, 06:00–07:30, 90 min) fits 10 pitches at ≤ 8 min each (4 pitch + 3 Q&A + 1 transition) with about 10 min of buffer — tight, not broken, but worth a dry-run check (`hoja-de-ruta-gtm-lab.md` F1). All-score-all (OQ-05) means 50 rubric fills: the scoring UI must let a juror score a team in under 2 minutes. |
| NFR-02 | M | Determinism | The engine, classification (via cache), encuestas, appended attributes, slide sorpresa and case triggers are reproducible from stored inputs (002/NFR-03, ADR-0001). No LLM decides who buys. |
| NFR-03 | M | Performance | One launch over 10,000 personas completes in under 5 s on the event deployment; 10 teams launching in the same minute don't time out. |
| NFR-04 | M | Calibration | Before the dry run, 10–15 known ideas run through the engine (roadmap C5): typical conversion lands in the low single digits of reach, and a known-bad idea doesn't rank first. |
| NFR-05 | M | Plan B | The engine runs from the command line on a canvas file without the platform (roadmap E5). |

## 6. La consigna (lo que se le cuenta a los equipos en la apertura)

> Guion de apertura — reemplaza cualquier versión anterior que diga solo "3 lanzamientos". Producto final, Rioplatense con voseo (NFR-09 de 001).

1. **Arrancás eligiendo una vertical** para tu startup, entre tres — eso define en qué mercado vas a competir. **Tu idea tiene que ser B2C**: le vendés a una persona, no a otra empresa. El simulador solo puede evaluar consumidores finales, así que una idea B2B no va a tener con qué medirse esta noche.
2. **Armás tu idea** en el Lab: el problema, a quién le vendés, tu modelo de negocio (precio, canales) y tu estrategia de marketing. No hay partes bloqueadas: escribís tu startup como una página, en el orden que quieras.
3. **Lanzás al mercado simulado**, hasta 3 veces durante la noche, cada uno con su propio horario de cierre. El simulador te devuelve tracción real: quién te compró, a qué costo, y por qué. Entre lanzamientos podés encuestar al mercado.
4. **Entre lanzamientos te van a llegar casos**: problemas reales de startup, armados a partir de tus propios números (no genéricos) — un costo de tarjeta que te come el margen, una zona donde no vendés y no sabés por qué, una regla provincial que no habías previsto. Los resolvés con tu equipo, documentando qué evidencia usaste, qué opciones consideraste y qué decidiste — y eso puede cambiar tu producto para el próximo lanzamiento.
5. **Podés pivotear hasta el último lanzamiento.** Nadie te va a decir si pivotear "es lo correcto" durante la noche — el jurado va a mirar después si la decisión tuvo fundamento.
6. **No hay una competencia por levantar plata real.** El jurado son inversores de verdad, pero acá no les vendés una ronda: les mostrás cómo pensaste tu negocio.
7. **Hay misiones secundarias**, opcionales: publicar contenido en la pestaña social y reaccionar a lo de otros equipos, pagarle a un consultor por información, armar una alianza con otro equipo para compartir un canal. No suman puntos del jurado; suman logros y reconocimiento.
8. **Cierra con un pitch** de 4 min + 3 min de preguntas ante el jurado, que ya vio tu recorrido completo en la plataforma antes de escucharte.
9. **Builders off the record** va a estar grabando tu proyecto durante la noche para sus redes — y van a premiar aparte al mejor video, sin que eso toque tu puntaje del jurado.

## 7. Constraints (C)

| ID | Constraint |
| --- | --- |
| C-01 | Same calendar as 001/002 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec). |
| C-02 | Work is split so at least two people can build in parallel: engine and agents (backend) vs. team, jury and staff screens (frontend), with the HTTP contract in [design §4](design.md) fixed first. |

## 8. Assumptions (A)

| ID | Assumption |
| --- | --- |
| A-01 | ~~Blocking risk: no market-simulation engine exists in code as of 2026-12-05.~~ **Taken over by this spec (2026-12-11):** FR-17/FR-18 build it, in the agent service, following the roadmap's B/C/D tasks. Until it lands, the provisional `launch` table and the demo seed stay. |
| A-02 | The 10-team headcount is final for the event (confirmed by Bernardo 2026-12-05), not subject to further change. |
| A-03 | The market dataset is synthetic: generated offline from a fixed seed and config with sourced or estimated distributions (roadmap B2), not real people. |

## 9. Open questions (OQ)

| ID | Question | Default / resolution | Blocks |
| --- | --- | --- | --- |
| OQ-01 | Rubric criterion weights? | Equal weight across all six. Accepted 2026-12-11. Weights live in config so the jury can change them before the pitch. | FR-04 |
| OQ-02 | Tie-break margin and method? | Within 2 points, re-discuss "Adaptabilidad". Accepted 2026-12-11. | FR-05 |
| OQ-03 | Does BOTR need any platform integration beyond a link field? | **Superseded 2026-12-08 (roster §2.1):** content goes to the internal social tab (FR-08), still no BOTR login. | FR-06 |
| OQ-04 | Is there more to the engagement/reward loop beyond the BOTR video prize? | **Resolved 2026-12-05:** main quest plus optional side quests (BR-08). Roster fixed 2026-12-08. | BR-08 |
| OQ-05 | Who scores — all jurors score all 10 teams, or are jurors split across a subset? | **All jurors score all teams** `(default)`. Aggregation averages over the jurors who scored each team, so a split works without code changes if the jury decides so on the night. | FR-02, FR-04 |
| OQ-06 | Does an "investor side quest" get built, reopening BR-02? | **Resolved 2026-12-08: no** (roster §3). BR-02 stands. | BR-02, BR-08 |
| OQ-07 | Should the Lab project past the night (breakeven, "valle de la muerte")? | Raised 2026-12-08 (roster §7). **Not for this event** `(default)`; reconsider after 18 Dec. | — |
| OQ-08 | Encuesta cost and cap? | Free, 3 encuestas per launch window, 100 personas each `(default)`; config. | FR-13 |
| OQ-09 | Alliance partners per team? | One alliance per team, for the whole night `(default)`. | FR-16 |

## 10. Out of scope (W)

- BOTR's own judging process for its video prize (external to this platform).
- A dedicated investor-pitch sub-mechanic separate from the final pitch, including "Inversor fantasma" and "Hablar con un inversor" (OQ-06 resolved: no).
- Side quests rejected or not selected on 2026-12-08 (roster §3, §4): clientes de carne y hueso, mentor sombra, competidor sorpresa, sabotaje legal + superar una crisis, ir a la feria, conseguir tu primer cliente piloto, inscribir la empresa, salir en la prensa.
- Anything that turns Lab progression, case outcomes or reactions into a visible score or ranking (002/BR-13 still holds).
- Forward projection past the event night (OQ-07).
- B2B markets (BR-07).

## 11. Changelog

- 2026-12-05: first draft, from the grill following the 2026-12-05 meeting notes (`brainstorm-notes.md`). Team count corrected 6 → 10. Rubric defined. Consigna drafted. OQ-04 and OQ-05 left genuinely open.
- 2026-12-05: added BR-07 (B2C only), closing a risk flagged in `propuesta-gtm-lab.md` that never made it into a requirement. Consigna (§6) updated to state it to teams up front.
- 2026-12-05: first full draft of the rubric moved to its own file, [`rubrica-jurado.md`](rubrica-jurado.md) (5-point scale per criterion, usage instructions for jurors, a scoring sheet). §4's rubric table replaced with a pointer, to avoid a second copy drifting out of sync.
- 2026-12-05: from Bernardo's weekly-meeting notes (pasted chat, registered in `brainstorm-notes.md`). Added BR-08 (main quest + side quests), resolving OQ-04. Broadened FR-06 from a passive "BOTR video link" into the content side quest BOTR actively judges. Added OQ-06: an investor-seeking side quest is back under consideration, which partially reopens BR-02 — flagged there and in Out of scope (§10), not decided either way yet.
- 2026-12-11: approved. Uriel signed off [`side-quest-roster.md`](side-quest-roster.md); its §8 steps folded in: roster into BR-08 and FR-08–FR-16, OQ-06 resolved (BR-02 stands), rejections moved to §10, OQ-07 opened for projection (not this event). BR-05 revised to match 004's vertical picker (category = vertical; interests come from the classifier). FR-06 now posts to the social tab. A-01 taken over: FR-17 (engine launch) and FR-18 (classifier) added, with NFR-03–05. Added BR-09–BR-12, FR-19 (scheduling pass), FR-20 (achievements match the roster), OQ-08, OQ-09, C-02. OQ-01, OQ-02, OQ-05 defaults accepted. Consigna §6 updated (verticals, encuestas, side quests).
- 2026-12-15: synced with PR #44 and PR #48 (no requirement changed). Design §2.4 rewritten as the two-step funnel; `GET /launches/window` gains `launches_done` and `max_launches`; vertical C is Salud y bienestar (PR #46) and its interests must follow; FR-17 points to the open launch-window question; design §11 notes the interviews backend (002/FR-13).
- 2026-12-15: launch windows decided in #62 (Uriel): one launch per window (window 1 to `cierre-l1`, 2 to `cierre-l2`, 3 to `cierre-l3`, from the saved schedule); a missed window loses only that window's launch; launch numbers stay sequential, max 3. FR-17 and design §2.8 and §11 updated; the open question is closed.
- 2026-12-15: status synced with `main`. Every FR is built (tests `test_003_fr02_*` to `test_003_fr20_*`, launch windows in PR #67). Open outside the code: T-41 UI/UX pass (#42, mostly done in PR #59, PR #63, PR #81), T-50 deploy (#43; PR #50 only prepared the quote and runbook), the dry run and code freeze (#68), Bedrock access and the eval suites (#66), and a demo seed whose `zona-fria` case no longer fires (#70).
