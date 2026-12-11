# Event dynamic v2 — final side-quest roster

Status: **decided by Bernardo (2026-12-08), signed off by Uriel (2026-12-11), folded into [`requirements.md`](requirements.md).** This supersedes the
earlier checkbox version of this file — every item below got an explicit call, not a tentative
tier. Once Uriel confirms, fold this into `requirements.md`: extend BR-08's roster with each
confirmed side quest (own FR, the way FR-06 covers content already), resolve OQ-06, and move the
rejected candidates into Out of scope (§10) instead of letting them silently disappear.

Bernardo's own framing: **this is the complete roster** — main quest (already confirmed, unchanged)
plus the side quests confirmed below. Anything not confirmed here is out, whether it got an
explicit "no" or wasn't mentioned at all (§4 keeps those listed, not deleted, so nothing vanishes
without a line in the record).

## 1. Main quest — unchanged, fixed

Same as before — listed only for context.

| # | Step | Source |
| --- | --- | --- |
| 1 | Elegir categoría (B2C only) | FR-01, consigna §6.1 |
| 2 | Armar la idea: problema, ICP/beachhead, modelo de negocio, estrategia de marketing | consigna §6.2 |
| 3 | Lanzar al mercado simulado, hasta 3 veces | consigna §6.3 |
| 4 | Resolver casos entre lanzamientos (evidencia + decisión logueada) | consigna §6.4, 002/BR-02 |
| 5 | Pivotar o perseverar, hasta el último lanzamiento | consigna §6.5 |
| 6 | Pitch final (4 min + 3 min preguntas) ante el jurado | consigna §6.7, NFR-01 |

## 2. Side quests — final roster (IN)

### 2.1 Content/BOTR reel + "Lanzar en público" → one feature: the internal social tab

**Merged, not two separate items.** The platform gets an internal social/content tab: teams post
the same reel/video/post that FR-06 already has BOTR judging, but now it's visible to every other
team too, not just a private link field BOTR reads. This is new platform scope, not the "0 code, a
wall + stickers" the feasibility sim costed "Lanzar en público" at — needs a feed UI and reactions
(below), so FR-06 itself needs a revision when this folds into `requirements.md`, not just a new FR
alongside it.

**New side quest born from this decision: reacting to other teams' posts.** A small, fixed set of
reaction stickers (Bernardo's examples: "I love this", "I would use this" — final Rioplatense
copy is a product-copy pass, not decided here) a team can drop on another team's post. Gives every
team a reason to check the tab beyond their own content, at zero jury impact (002/BR-13 stays
intact — reactions are a social signal, never a score).

*Cost: real new platform work — a feed view + a lightweight reaction mechanic. Needs an engineering
estimate before this goes into `requirements.md`'s FR list (not yet sized, unlike the rest of this
roster).*

### 2.2 Slide sorpresa personalizada

Unchanged from the brainstorm: organizers hand the team a slide built from their own decision log
(a pivot that didn't pan out, a persevere call that aged badly) right before pitching; they work it
in live. Zero new platform mechanic — reuses the same evidence the jury's Adaptabilidad criterion
already needs.

**Clarified 2026-12-08: "con el contenido, sin style."** The slide is the raw content pulled
straight from the decision log — no per-team design pass, no deck-making. This drops the organizer
prep estimate below: if it's a plain auto-pulled summary (even a printed card, not a designed
slide), the ~10 min/team was assuming manual slide-building that this explicitly rules out.

*Cost: 0 code, organizer prep time now closer to "print/pull the data," not "design a slide" —
worth a fresh time estimate once it's clear whether this is fully automated or still
organizer-assembled from raw data.*

### 2.3 Consultor pago por información privilegiada

**Human, not platform-AI** (leaning, per Bernardo 2026-12-08) — a real recruited expert, not a
mentor, not an AI persona.

**New mechanic clarified this round — a data-gap rule:** if a team asks the consultor for a data
point the simulated market doesn't cover yet (Bernardo's example: número de personas ciegas en el
mercado), the consultor/organizers do quick research and **append it to the persona dataset**
(`hoja-de-ruta` B3) before handing it back — not just answer once and forget it. The same rule
applies symmetrically if a team's own encuesta (002/D2) surfaces an uncovered data point: it gets
researched and appended the same way. Net effect: the market model gets richer as the night goes,
and if a second team asks the same question later, the gap is already filled. **Confirmed 2026-12-08
as an explicit dependency**, not just a nice-to-have — both the consultor mechanic and encuestas
need this to work at all.

**Two more pieces clarified 2026-12-08:**

- **The organizer side needs its own query tool.** Whoever plays the consultor (an organizer, or
  the recruited expert) needs a way to actually query the persona dataset live — not dig through
  raw data by hand mid-event. This is the organizer-facing half of the mechanic, separate from
  anything the team sees.
- **Encuestas al mercado (002/D2) get a real sample size and selection rule:** ~100 random people
  per encuesta (not the ~30 `hoja-de-ruta` D2 currently assumes), drawn randomly from the market —
  not filtered to the team's own ICP, the way FR-13's profile interviews are. This is market-wide
  research, a different shape of question than FR-13's targeted interviews.

*Cost: 0 new platform code for the consultor mechanic's human side, but three real dependencies
now: (1) an organizer-facing query tool over the persona dataset, (2) the data-gap
append-on-demand rule (touches the dataset's contract, hoja-de-ruta B3/A2 schema), and (3) D2's
encuestas sample size moving from 30 to ~100 random. None of this existed as a requirement before
this decision — worth sizing alongside the other items in §5. Also needs 1 recruited subject-matter
expert for the night.*

### 2.4 Diario de la noche / noticias de mercado ficticias

Confirmed — and explicitly **equated with "Algo general que afecte a todos los equipos"** (the
previously-tepid idea): they're the same thing, not two separate asks. Implemented via the existing
per-team cases mechanic (002/FR-03, BR-02) — Bernardo's own example of a genuinely shared case: a
demand contraction that lowers every team's simulated users' budget by some %.

**Scope note for `requirements.md`:** 002/FR-03/BR-02 are framed as *reactive, per-team* stimuli
triggered off a team's own data. A broadcast case like "budget drops X% for everyone" is a new
variant — fired to all 10 teams at once with the same (or team-scaled) effect — not just another
per-team template. Worth its own line when this gets specced, not assumed to fall out of FR-03 as
written today.

**Timing pinned 2026-12-08:** fires before the last launch — i.e. sometime before `cierre-l3`
(04:30, `schedule.yaml`), inside the "Pivot, sub-entregas y descanso" block, so every team still has
a launch left to react to it with. This is the one item in this roster whose scheduling question
(§6) is already answered; the rest still need a pass.

*Cost: content/writing only, reuses the cases engine once it exists (same A-01 dependency as the
rest of the market engine).*

### 2.5 Pitch inverso → reframed as "Fuck-up night"

**Go**, but the mechanic changed completely from the original brainstorm (defending the worst
version of your idea for 30s). New framing: a dedicated slot mid-event where organizers and teams
sit together informally, 2 minutes each, and just talk about what's gone wrong so far — candid, not
scored, not staged as a pitch. Bernardo's own suggestion: this could even happen during the cena/
asado block (23:00–00:00) rather than its own separate slot.

*Cost: 0 platform code — pure facilitation. Needs organizers rotating between tables quickly; exact
timing is still a scheduling-pass question (see §6), same as everything else in this roster.*

### 2.6 Conseguir una alianza

**Go**, and the open sub-question from the last round is resolved: it's **mechanical, not just
narrative**. Bernardo's framing: it'd be good if allied teams can **share the cost of a marketing
channel** — a cheaper way for both to reach customers. This ties directly into 002/C2 (channel
pricing: a budget buys reach), so it needs new engine logic for a channel spend split between two
teams, not just a physical "alliance board" with zero engine cost.

*Cost: real engine work, not "0 code, a physical board" as the feasibility sim had it — and it
inherits A-01 (the market/channel engine doesn't exist in code yet) as a hard dependency. Flag this
one for an engineering estimate too, same as 2.1's social tab.*

## 3. Explicitly out

- **Clientes de carne y hueso** — no (Bernardo, 2026-12-08).
- **Inversor fantasma** — no (Bernardo, 2026-12-08).
- **Mentor sombra** — already dropped in the previous round ("mm weird"), reconfirmed by omission
  here.

**OQ-06 resolution:** with Inversor fantasma rejected and "Hablar con un inversor" not selected
either (§4), **no investor side quest makes the event.** BR-02 (no real investor-seeking during the
Lab) stands as originally written, unmodified. Per Bernardo's own earlier framing, the roster needed
another side quest of similar weight if the investor mechanic didn't make it — §2 above (five
confirmed side quests plus the social tab) covers that.

## 4. Not selected — dropped by omission, not individually rejected

Bernardo's 2026-12-08 round covered everything that's going in; these simply weren't part of that
list, so per his own framing ("this will be all... we will be including") they're out for this
event. Keeping the line here, not deleting it, in case any of these comes back for a future event:

- Competidor sorpresa
- Sabotaje legal + Superar una crisis (paired)
- Ir a la feria
- Conseguir tu primer cliente piloto
- Hablar con un inversor
- Inscribir la empresa
- Salir en la prensa

## 5. New engineering this roster adds — not in the original feasibility sim's cost ledger

The feasibility sim (`engagement-loop-feasibility-sim.md`) costed most of this roster as "0 code."
Four of this round's decisions change that:

| Item | Why it's not 0 code anymore |
| --- | --- |
| Social tab + reactions (2.1) | New feed UI and reaction mechanic — real platform feature, unsized. |
| Consultor pago's query tool + data-gap rule (2.3) | An organizer-facing query tool over the persona dataset, plus a way to append a new attribute to it mid-event. |
| Encuestas al mercado sample size (2.3) | 002/D2 moves from ~30 to ~100 random people per encuesta — a scope change to an existing roadmap task, not yet a formal FR anywhere. |
| Conseguir una alianza's shared channel (2.6) | New engine logic on top of 002/C2, blocked on A-01 (market engine not yet built). |

Worth an engineering-effort estimate for these four specifically before they go into
`requirements.md`'s FR list — unlike 2.2 (now even cheaper, see "sin style" above), 2.4 and 2.5,
which stay genuinely low/zero-cost.

## 6. Still open: scheduling pass

Exact timing for every new item in §2 is still unplaced on `schedule.yaml`, **except Diario de la
noche (2.4), now pinned to before the last launch.** Bernardo's own note on Pitch inverso/Fuck-up
night ("falta confirmar cuándo hacerlo a nivel cronograma") still applies to everything else. A
scheduling pass against the real event-night schedule is a separate step after Uriel's sign-off,
not a blocker to confirming the roster itself.

## 7. Open question, not part of this roster: how the Lab shows projection

Raised 2026-12-08, explicitly **not yet decided** — logging it here so it isn't lost, but it's a
traction-sheet question (002/FR-19, E3; `hoja-de-ruta` "Extras" #1: PMF/LTV-CAC), not a side quest:
should the Lab project forward past the event night — when the startup would start being
profitable, the "valle de la muerte" (the cash-burn runway before breakeven)? Needs its own design
pass; tracked as a new open question (OQ) the next time `requirements.md` gets a grilling round, not
resolved here.

## 8. Next step

Show this to Uriel. Once he confirms:

1. Fold §2 into `requirements.md` as BR-08 roster extensions (own FR per item, like FR-06 already
   has for content).
2. Write OQ-06's resolution (§3) directly into that row.
3. Move §3/§4's rejections into Out of scope (§10).
4. Size the four items flagged in §5 before committing to them in the plan.
5. Run the scheduling pass (§6) against `schedule.yaml`.
6. Open an OQ for §7's projection/valley-of-death question next time `requirements.md` is grilled.
