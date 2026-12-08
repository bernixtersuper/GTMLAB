# Event dynamic v2 — final side-quest roster (pending Uriel's sign-off)

Status: **decided by Bernardo (2026-12-08), pending Uriel's confirmation.** This supersedes the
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

*Cost: 0 code, ~10 min organizer prep/team (~100 min staff time total).*

### 2.3 Consultor pago por información privilegiada

**Human, not platform-AI** (leaning, per Bernardo 2026-12-08) — a real recruited expert, not a
mentor, not an AI persona.

**New mechanic clarified this round — a data-gap rule:** if a team asks the consultor for a data
point the simulated market doesn't cover yet (Bernardo's example: número de personas sordas), the
consultor/organizers do quick research and **append it to the persona dataset** (`hoja-de-ruta` B3)
before handing it back — not just answer once and forget it. The same rule applies symmetrically
if a team's own encuesta (002/D2) surfaces an uncovered data point: it gets researched and appended
the same way. Net effect: the market model gets richer as the night goes, and if a second team asks
the same question later, the gap is already filled.

*Cost: 0 new platform code for the consultor mechanic itself, but this data-gap rule touches the
market dataset's contract (hoja-de-ruta B3, A2 schema) — needs a simple way for a human to append a
new attribute to the 10k-person dataset mid-event, which didn't exist as a requirement before this
decision. Also needs 1 recruited subject-matter expert for the night.*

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
Three of this round's decisions change that:

| Item | Why it's not 0 code anymore |
| --- | --- |
| Social tab + reactions (2.1) | New feed UI and reaction mechanic — real platform feature, unsized. |
| Consultor's data-gap rule (2.3) | Needs a way to append a new attribute to the persona dataset mid-event. |
| Conseguir una alianza's shared channel (2.6) | New engine logic on top of 002/C2, blocked on A-01 (market engine not yet built). |

Worth an engineering-effort estimate for these three specifically before they go into
`requirements.md`'s FR list — unlike 2.2, 2.4 and 2.5, which stay genuinely low/zero-cost.

## 6. Still open: scheduling pass

Exact timing for every new item in §2 is still unplaced on `schedule.yaml` — Bernardo's own note on
Pitch inverso/Fuck-up night ("falta confirmar cuándo hacerlo a nivel cronograma") applies to the
whole roster, not just that one. A scheduling pass against the real event-night schedule is a
separate step after Uriel's sign-off, not a blocker to confirming the roster itself.

## 7. Next step

Show this to Uriel. Once he confirms:

1. Fold §2 into `requirements.md` as BR-08 roster extensions (own FR per item, like FR-06 already
   has for content).
2. Write OQ-06's resolution (§3) directly into that row.
3. Move §3/§4's rejections into Out of scope (§10).
4. Size the three items flagged in §5 before committing to them in the plan.
5. Run the scheduling pass (§6) against `schedule.yaml`.
