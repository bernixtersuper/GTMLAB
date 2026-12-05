# 003 — Event dynamic v2: team count, jury rubric, consigna and engagement

Status: **draft, grilling** (some OQ open, marked `(default, confirm)`) · Owner: Bernardo · Target: same calendar as 001/002 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec)

Builds on [001](../001-gtm-lab-agent/requirements.md) and [002](../002-startup-cases-and-workspace/requirements.md). IDs here are new and permanent. 001/002 IDs are cited as `001/FR-04`, `002/BR-13`. Raw brainstorm this spec is distilled from: [`brainstorm-notes.md`](brainstorm-notes.md).

## 1. Purpose

001 and 002 built the platform (agent, cases, workspace, cash, schedule) around an assumption of 6 teams and never actually defined how a winner gets picked — checkpoints and cases were deliberately kept out of any score (002/BR-13), which leaves the jury with a rubric that was only ever sketched as an open question in `propuesta-gtm-lab.md` § jurado and never resolved. Meanwhile the event itself grew in two ways nobody folded back into the specs: the real headcount is 30–40 people in 10 teams, not 6, and the simulator the team is building (cases, cash, decision log, hypotheses, retros) is considerably richer than "3 lanzamientos," which is all the landing page says today.

This spec: (a) corrects the team count everywhere it's assumed, (b) defines the jury rubric that actually gets handed out the night of the event, (c) writes down the consigna — the plain-language brief read to teams at apertura — so it matches what the platform really does, and (d) resolves the brainstormed ideas from the 2026-12-05 meeting (category selection, the investor-pitch wording, Builders off the record) into concrete, buildable or explicitly-rejected decisions.

## 2. Actors

Same as [002 §2](../002-startup-cases-and-workspace/requirements.md). No new platform actor: **Builders off the record (BOTR)**, the event's media partner, records and posts team videos externally and runs its own prize independent of the platform (see BR-06); it never logs in or touches team data.

## 3. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | The event runs with **10 teams of 3** (30–40 participants), not 6. Every place 001/002 sized something off "6 teams" (jury on-duty coverage, per-wave case load, pitch-block timing) is recalculated against 10 (see §5 NFR-01). |
| BR-02 | The Lab night never includes a mechanic for seeking real investment or money from the jury or sponsors. The only "sell the idea to investors" moments are the final pitch (the jury acts as investors) and 002/FR-27's investor-practice case — neither moves real money or counts as fundraising. **Under reconsideration (2026-12-05, see OQ-06):** Bernardo is weighing a high-difficulty "investor side quest" (short fictional fundraising meetings) that would partially reopen this rule. This BR holds as written until OQ-06 is decided. |
| BR-03 | Every jury rubric criterion (§4 FR-02) must be answerable from what the team actually posted in the platform (decision log, case resolutions, traction sheet, cash ledger) and/or the live pitch and Q&A — never from a juror's impression of effort, polish or likability. |
| BR-04 | The "adaptability" criterion specifically must be checked against the decision log and case-resolution history, not just whatever the team claims in the pitch. A pivot (or a deliberate "we held" call) only counts if it's logged with the evidence that prompted it (001/FR-04, 002/BR-03). |
| BR-05 | A team's starting category/vertical is a one-time choice from the closed interest list (`hoja-de-ruta-gtm-lab.md` B1), made during ideación. It seeds the team's initial market segment and which case templates can fire for them (extends 002/BR-02's deterministic triggers). |
| BR-06 | BOTR's best-video prize is awarded by BOTR, independently of the jury rubric, and never factors into anything the jury scores or ranks (extends 002/BR-13's no-leaderboard rule to this prize track). |
| BR-07 | **Ideas are B2C only.** The simulator's market is consumer personas (002/BR-07's Argentina-only market); it can't evaluate a B2B idea. This was flagged as a risk in `propuesta-gtm-lab.md` § construcción y riesgos but never made it into a BR or the consigna — it must be stated in both the convocatoria (team sign-up, owned by the landing/inscripción flow, not this repo) and the consigna (§6) before teams commit to an idea. |
| BR-08 | **Main quest + side quests.** The night has one required path (the main quest: idea, beachhead/ICP, launches, responding to case stimuli, the final pitch — already §4/§6) plus optional side quests teams can put extra effort into based on their own strengths, not everyone's. Side quests never gate or feed the main quest's rubric (extends 002/BR-13): their rewards are their own (a prize, recognition), never jury points. This is the resolution to OQ-04 — the engagement loop stays fresh by letting different teams lean into different side quests, not by a single mechanic everyone must do. |

## 4. Functional requirements (FR)

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-01 | M | **Category/vertical selection.** The first field of the Lab canvas (002/FR-29), before free-text, is the team's category, chosen once from the closed interest list. | A new team can't write its startup page until it picks a category. The choice is recorded and visible to the jury. |
| FR-02 | M | **Jury rubric**, shown per team alongside the 001/FR-11 timeline, before the pitch. Six criteria, each scored 1–5 with written anchors for 1/3/5 so two jurors scoring the same evidence land close together: | — |
| FR-03 | M | **Rubric evidence links.** Each rubric criterion in the jury view links straight to the platform data it should be judged from (a decision-log entry, a case resolution, the traction sheet, the cash ledger), so a juror never has to go hunting mid-pitch. | Opening "Adaptabilidad" for a team shows its pivot/persevere decisions and the launch/case that triggered each, not just a text box. |
| FR-04 | M | **Scoring aggregation.** Each juror scores all six criteria per team independently (FR-02). A team's final score is the sum across criteria, averaged across jurors `(default, confirm)`. | Five jurors scoring the same team produce one averaged total, stored with every individual score kept (never overwritten). |
| FR-05 | S | **Tie-break.** When two teams' totals are within [X points, `(default: 2, confirm)`], the jury breaks the tie by re-discussing "Adaptabilidad" specifically — the one criterion the simulator, not the pitch, is built to surface. | A documented tie-break happened and is recorded with which teams and why. |
| FR-06 | S | **Content side quest (BR-08).** Teams can optionally make social content about their startup (a reel, a post) — purely optional, orthogonal to the main quest. BOTR, as the event's media/social partner, gives it a valoración/puntaje and its own prize. The workspace/Demo tab (002/FR-18) gets an optional field for a link to the content once it's posted, shown read-only to the jury as colour, never as a rubric input. | A team can paste a link after the event night; it never appears as a scored field anywhere. BOTR's scoring happens outside the platform. |
| FR-07 | M | **Consigna.** The apertura stage (schedule.yaml `apertura`, 20:00–20:30) is scripted from §6 below, read or handed to every team, and matches what the platform actually does (no mention of "3 lanzamientos" as the whole story). | The landing page and any printed consigna cite this spec, not a shorter summary that undersells the simulator. |

### Rubric (FR-02)

Full criteria, anchors and the scoring sheet: [`rubrica-jurado.md`](rubrica-jurado.md) — that file
is canonical; this spec cites it rather than keeping a second copy that can drift. Six criteria
(problema real, ICP, precio y canales, adaptabilidad, pitch y ejecución, competencia y
alternativas), each 1–5, equal weight by default (OQ-01), tie-break on "Adaptabilidad" (OQ-02).

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Jury load | With 10 teams, checkpoint rulings (001/OQ-02, live overnight) roughly go from 18 to 30 submissions across the night (3 checkpoints × 10 teams), and the pitch block (schedule.yaml `pitches`, 06:00–07:30, 90 min) fits 10 pitches at ≤ 8 min each (4 pitch + 3 Q&A + 1 transition) with about 10 min of buffer — tight, not broken, but worth a dry-run check (`hoja-de-ruta-gtm-lab.md` F1). |
| NFR-02 | M | Determinism | Category selection and its effect on which case templates can fire follow 002/NFR-03 (deterministic, reproducible from inputs). |

## 6. La consigna (lo que se le cuenta a los equipos en la apertura)

> Borrador del guion de apertura — reemplaza cualquier versión anterior que diga solo "3 lanzamientos". Producto final, Rioplatense con voseo (NFR-09 de 001).

1. **Arrancás eligiendo una categoría** para tu startup, de una lista cerrada — eso define en qué mercado vas a competir. **Tu idea tiene que ser B2C**: le vendés a una persona, no a otra empresa. El simulador solo puede evaluar consumidores finales, así que una idea B2B no va a tener con qué medirse esta noche.
2. **Armás tu idea** en el Lab: el problema, a quién le vendés, tu modelo de negocio (precio, canales) y tu estrategia de marketing. No hay partes bloqueadas: escribís tu startup como una página, en el orden que quieras.
3. **Lanzás al mercado simulado**, hasta 3 veces durante la noche, cada uno con su propio horario de cierre. El simulador te devuelve tracción real: quién te compró, a qué costo, y por qué.
4. **Entre lanzamientos te van a llegar casos**: problemas reales de startup, armados a partir de tus propios números (no genéricos) — un costo de tarjeta que te come el margen, una zona donde no vendés y no sabés por qué, una regla provincial que no habías previsto. Los resolvés con tu equipo, documentando qué evidencia usaste, qué opciones consideraste y qué decidiste — y eso puede cambiar tu producto para el próximo lanzamiento.
5. **Podés pivotear hasta el último lanzamiento.** Nadie te va a decir si pivotear "es lo correcto" durante la noche — el jurado va a mirar después si la decisión tuvo fundamento.
6. **No hay una competencia por levantar plata real.** El jurado son inversores de verdad, pero acá no les vendés una ronda: les mostrás cómo pensaste tu negocio.
7. **Cierra con un pitch** de [4 min + 3 min de preguntas] ante el jurado, que ya vio tu recorrido completo en la plataforma antes de escucharte.
8. **Builders off the record** va a estar grabando tu proyecto durante la noche para sus redes — y van a premiar aparte al mejor video, sin que eso toque tu puntaje del jurado.

## 7. Constraints (C)

| ID | Constraint |
| --- | --- |
| C-01 | Same calendar as 001/002 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec). |

## 8. Assumptions (A)

| ID | Assumption |
| --- | --- |
| A-01 | **Blocking risk, not yet resolved:** no market-simulation engine (personas, affinity tree, channels, launch execution) exists in code as of 2026-12-05 — only the surrounding platform does (`handoff.md` blocker 2). This spec's rubric and cases both depend on real traction data existing; without the engine, "Precio y canales" and "Adaptabilidad" have no real evidence to judge from. |
| A-02 | The 10-team headcount is final for the event (confirmed by Bernardo 2026-12-05), not subject to further change. |

## 9. Open questions (OQ)

| ID | Question | Default / resolution | Blocks |
| --- | --- | --- | --- |
| OQ-01 | Rubric criterion weights? | Equal weight across all six `(default, confirm)`. | FR-04 |
| OQ-02 | Tie-break margin and method? | Within 2 points, re-discuss "Adaptabilidad" `(default, confirm)`. | FR-05 |
| OQ-03 | Does BOTR need any platform integration beyond a link field? | No — external recording/posting, one read-only link field in the Demo tab `(default, confirm)`. | FR-06 |
| OQ-04 | Is there more to the engagement/reward loop beyond the BOTR video prize? | **Resolved 2026-12-05 (weekly notes):** the event is a main quest (idea → beachhead/ICP → launches → cases → pitch, mandatory) plus optional side quests teams invest in by their own strengths (BR-08). Content (reels/posts, BOTR-judged, FR-06) is the first confirmed side quest. Which other side quests make the roster is still open — see OQ-06. | BR-08 |
| OQ-05 | Who scores — all jurors score all 10 teams, or are jurors split across a subset? | **Open — needs Bernardo.** With 10 teams and up to 5 jurors, all-score-all means 50 rubric fills during/after a 90-minute pitch block; a split needs a rule for which jurors see which teams beforehand (so their platform review, not just the pitch, is informed). | FR-02, FR-04 |
| OQ-06 | Does an "investor side quest" get built (short fictional fundraising meetings), reopening BR-02? | **Open — needs Bernardo.** From the 2026-12-05 weekly: Bernardo doesn't rule it out — sees it as a real, currently-unavailable learning moment — but flags it as the highest-difficulty side quest candidate (new deterministic rules for fictional investor offers, competes with the engine's own build time, A-01). His own framing: if this doesn't make it, the roster needs another side quest of similar weight to carry the engagement loop. | BR-02, BR-08 |

## 10. Out of scope (W)

- BOTR's own judging process for its video prize (external to this platform).
- A dedicated investor-pitch sub-mechanic separate from the final pitch — **under reconsideration as a side quest, not flatly rejected anymore** (see OQ-06).
- Anything that turns Lab progression or case outcomes into a visible score or ranking (002/BR-13 still holds).

## 11. Changelog

- 2026-12-05: first draft, from the grill following the 2026-12-05 meeting notes (`brainstorm-notes.md`). Team count corrected 6 → 10. Rubric defined. Consigna drafted. OQ-04 and OQ-05 left genuinely open.
- 2026-12-05: added BR-07 (B2C only), closing a risk flagged in `propuesta-gtm-lab.md` that never made it into a requirement. Consigna (§6) updated to state it to teams up front.
- 2026-12-05: first full draft of the rubric moved to its own file, [`rubrica-jurado.md`](rubrica-jurado.md) (5-point scale per criterion, usage instructions for jurors, a scoring sheet). §4's rubric table replaced with a pointer, to avoid a second copy drifting out of sync.
- 2026-12-05: from Bernardo's weekly-meeting notes (pasted chat, registered in `brainstorm-notes.md`). Added BR-08 (main quest + side quests), resolving OQ-04. Broadened FR-06 from a passive "BOTR video link" into the content side quest BOTR actively judges. Added OQ-06: an investor-seeking side quest is back under consideration, which partially reopens BR-02 — flagged there and in Out of scope (§10), not decided either way yet.
