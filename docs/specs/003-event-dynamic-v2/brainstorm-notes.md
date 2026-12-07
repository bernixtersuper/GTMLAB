# Event dynamic v2 — brainstorm notes (raw)

Status: **grilling** — not a spec yet. This registers raw input before it becomes requirements
(`docs/specs/README.md` flow: grill → requirements.md → design.md → plan.md). Nothing here is
decided until it's folded into a requirements.md with an ID.

Source: conversation with Bernardo, 2026-12-05. Supersedes the "6 teams" assumption in
[001](../001-gtm-lab-agent/requirements.md) and [002](../002-startup-cases-and-workspace/requirements.md).

## Firm decisions (confirmed by Bernardo, ready to become requirements)

- **10 teams of 3** (30–40 participants), not 6. This changes 001 A-03/jury-coverage math and
  002's per-wave case load assumptions — both specs need a pass.
- **Jury rubric**, aimed at low subjectivity, evidenced from the platform (decision log, launches,
  case resolutions) plus the live pitch and Q&A. Criteria named so far:
  - Is the problem real
  - ICP quality (well-defined, not generic)
  - Price and channel choices justified
  - Team adaptability: did they pivot when the simulator's cases/traction said they should, or
    correctly persevere when the evidence said to hold — judged from the actual decision trail,
    not just the pitch's retelling
- **It's an ideathon**, not a coding hackathon (already established).
- **No investor-seeking mechanic during the Lab.** The night is about building and validating the
  business, not raising money mid-event.
- **Success criterion:** participants leave with the felt experience of having run a real startup.
- **Risk to design against:** the night becoming boring/monotonous from too much time just typing
  to the coaching agent. Mitigation direction: more real-life-feeling actions, fewer chat-only steps.

## Draft dynamic (from the meeting notes, not yet complete)

1. Teams already formed (preassigned, per 002 FR-?)
2. Pick a category
3. Brainstorming
4. Submit the idea
5. Business model
6. Marketing strategy
7. Start receiving cases to resolve, based on what they submitted
   - Note from the meeting: this part "sale fácil" (comes easily/quickly) after a couple hours —
     read as: once the base inputs exist, case generation and resolution flow smoothly; not yet
     confirmed this means difficulty is fine as-is.
8. Since there's no physical product being built, the team needs to stay occupied/engaged for the
   rest of the night — this is the design problem the rest of this doc is for.

## Ideas on the table (not yet filtered — flagged for a decision)

- **Dedicated Instagram campaign mechanic**, tied to **Builders off the record (BOTR)** — resolved
  2026-12-05: BOTR is the ideathon's **media partner**. They record video of each team's project
  during the night and post it to their own social channels. Not a mystery anymore, but the
  in-platform mechanic (if any) is still undesigned.
- **Side-quest idea (new, 2026-12-05):** BOTR sponsors a prize for the best team video — a track
  that runs alongside the main GTM Lab scoring, not part of the jury rubric. Fits the "social/
  esthetic" reward direction (content the team can show off outside the event) without touching
  the no-leaderboard rule (002/BR-13), since it's BOTR's own call, not a platform score.
- **Pitch to "sell to investors" during the event.** As worded, this conflicts directly with "no
  investor-seeking during the Lab" above. Proposed resolution (pending Bernardo's confirmation):
  this is the same thing as the existing final pitch (jury = investor-types) described loosely, not
  a separate mechanic — 002/FR-27's investor-practice case (hard questions at 04:30, no real money)
  already covers "feels like talking to investors" without breaking the rule.
- **Reward/progression loop** ("para que se mantenga engaging tiene que haber una recompensa que
  se mantenga gratificante... pensar en el proyecto y obtener cosas a cambio") — the BOTR video
  prize is one concrete piece of this now; still open whether there's more to it (narrative/
  progress-visibility pieces, see the three directions sketched in chat on 2026-12-05).

## Weekly follow-up (2026-12-05, pasted WhatsApp notes from Bernardo)

Raw, verbatim thinking behind BR-08/OQ-06 in `requirements.md`:

> pero el eje de nuestro evento es que sea un engagement loop constante / yo lo pienso como un
> juego / Tenes que hacer una startup y podes poner mucho esfuerzo y hacer muchas cosas o hacer lo
> necesario / entonces hay un main quest y side quests / EL main quest es crear la idea, definir
> beachead, icp lanzar, responder a los estimulos del mercado pitchear / pero lo que mantiene a la
> ideathon fresca y unica es que segun el tipo de equipo que se arme puedan poner esfuerzo en los
> sidequest con los que hacen mas fit / por ejemplo se me ocurria que hagan contenido para redes /
> ponele subir un reel de tu startup o un post es un side quest / ahi puede incluso builders off
> the record dar una valoracion o puntaje ya que son el eje de redes del evento / despues de lo que
> conte en la weekly y no termino de considerar que sea imposible es esto de tener mini reuniones
> para buscar inversion / siento que puede ser un re aprendizaje y es algo que no se hace
> actualmente / es como el que mas dificultad implica pero si no es ese hay que tener otro side
> quest que mantenga el engagement loop

Synthesis (what changed because of this):

- **Main quest / side quest framing** is the actual answer to OQ-04 — not a single reward
  mechanic, but a structure where teams choose where to put extra effort based on what their team
  is good at. Formalized as BR-08.
- **Content side quest** (reel/post about the startup, BOTR gives it a valoración/puntaje) is the
  first confirmed side quest — broadens the earlier "BOTR video prize" idea from a passive link
  field into an actual quest with BOTR actively judging it. FR-06 updated accordingly.
- **Investor-seeking is back on the table**, explicitly as the highest-difficulty side quest
  candidate, not a firm decision. Bernardo's own words: if it doesn't make it in, the roster needs
  another side quest carrying similar weight. This directly reopens BR-02 ("no investor-seeking
  mechanic") — tracked as OQ-06, not silently resolved either way.

## Known gaps from the current build (surfaced earlier in this conversation, not from the meeting notes)

- No market-simulation engine exists in code yet (personas, affinity tree, channels, launch
  execution) — only the surrounding platform (cases, checkpoints, cash, decisions, workspace) is
  built. ~13 days to the event as of 2026-12-05.
- Rubric criterion *weights*, how multiple jurors' scores combine, and the tie-break method are
  still undefined anywhere (raised in `propuesta-gtm-lab.md` § jurado, never resolved).

## Team brainstorm thread, 2026-12-06 (WhatsApp with Victoria Escobar TT, plus a Claude session)

Raw ideas pasted from a same-day WhatsApp thread with Victoria, filtered and ranked with Claude.
Ranking is based on Bernardo's own reactions where the chat shows one explicitly — marked
**no reaction yet** where it doesn't, so this list isn't read as more decided than it is.

### Structural insight (from Claude's read of the batch)

Most of these ideas are neither side quests (BR-08: optional, team-chosen by strength) nor cases
(002/BR-02: reactive, triggered off a team's own data). They're **scheduled story beats everyone
hits at a fixed hour** — a third category that already has a home: 002/FR-30's event schedule
already supports a `kind` of "mini event" alongside stages and checkpoints. Calling these "hitos"
and slotting them into the schedule costs no new engine work, just new schedule entries.

### Ranked ideas

**Liked best — explicit strong positive from Bernardo:**

1. **Slide sorpresa, personalizada.** Original idea: an organizer hands a random slide right
   before pitching and the team has to work it in naturally. Bernardo: *"uu es muy buena"* — then
   extended it himself: *"como nosotros conocemos sus fuertes y sus debilidades les podemos hacer
   una slide con las cosas que salieron mal, y ellos tienen que incluirlo"*. This is the stronger
   version — the slide is built from the team's own decision log / case history (a pivot that
   didn't pan out, a persevere call that aged badly), not a random draw. Surfaces the same evidence
   the jury's "Adaptabilidad" criterion needs (002/BR-04), live on stage, with zero new platform
   mechanic. Supersedes the earlier plain "random slide" draft.
2. **Consultor pago por información privilegiada.** A real person (explicitly *not* a mentor, not
   AI — Victoria: *"no, real, alguien crack"*) who sells what the free interview mechanic can't: a
   deep market study (5–6 thousand people) too expensive to give away for free. Bernardo proposed
   the mechanic himself and confirmed it: *"si banque"*. Maps onto 002/FR-13's existing interview
   cap (default 30/launch window) and BR-10/11's cash ledger — paying to blow past the cap, same
   spirit as BR-06's influencer pricing formula. Open fork, needs Bernardo's call: pure platform
   mechanic (cheap, reuses FR-13) vs. an actually-recruited human at a "consultant desk" (ops cost,
   closer to his own "alguien crack" framing).
3. **Clientes de carne y hueso.** Invited guests play real users who approach teams in person with
   complaints or requests, tied to the team's own numbers. Bernardo: *"uuuu"*. Zero platform
   mechanics needed live; logged afterward as a decision-log entry, same as any other evidence.
   Real cost is ops: recruiting and briefing enough volunteers with team-specific scripts for 10
   teams.
4. **Inversor fantasma** (Claude's suggestion, not Victoria's): an organizer in an "angel investor"
   role corners a team in person for two sharp, unscored questions — no new deterministic rules,
   no engine dependency (unlike the original OQ-06 framing of a full fictional-fundraising-meeting
   mechanic). Bernardo: *"the last english one is a good candidate"*. **Candidate to close OQ-06**
   as "yes, but as a live event, not a platform mechanic" — not yet formally resolved in
   `requirements.md`, pending Bernardo confirming this (rather than, or alongside, Victoria's
   separate "Hablar con un inversor" hito below) is the actual answer.

**Noted, reaction unclear or already in-flight — not yet candidates, not yet dropped:**

5. **Diario de la noche / noticias de mercado ficticias.** Already being built via the existing
   cases mechanic. Bernardo: *"si, es lo que vamos a hacer con la parte de casos... pero van a ser
   unicos a tu startup"* — redirected from a shared feed to per-team, deterministic cases. Not
   really an open "idea" anymore so much as confirmed scope.
6. **Algo general que afecte a todos los equipos** (Victoria's push for a shared/global moment,
   distinct from per-team cases). Bernardo: *"okay no es imposible"* — tepid, not rejected, not
   embraced. Still open; see the global-flavor options below (Boletín del canal, Lanzar en
   público) as cheaper ways to answer this than a real shared engine effect.
7. **Pitch inverso.** Before the real pitch, each team defends the worst version of their idea for
   30 seconds, to see what risks they recognize. Posted with a laugh in the chat, but the
   attribution (Bernardo's reaction vs. Victoria's own amusement at her idea) isn't clean in the
   raw log — **no clear reaction from Bernardo yet**, flagging rather than ranking it.

**Proposed, no reaction yet — need Bernardo's read:**

8. **Competidor sorpresa.** Mid-night, an organizer "launches" a rival startup against one team
   (with a competitor profile/card), who has to react. Cheap: reuses 002/FR-03 (live-publish a case
   to a chosen team) as a new case template, no new engine work.
9. **Sabotaje legal** + **Superar una crisis**, as a pair. One team's one allowed "sabotage" (a
   public dig, an uncomfortable question in the diario de la noche — capped at one per team, clear
   rules per Victoria) could literally be the crisis the target team has 5 minutes to resolve with
   a public statement. Elegant fit, but needs guardrails before it's spec-able: rate-limited,
   organizer-moderated before anything posts, no access to the other team's real private data
   (002/BR-09 team isolation stays intact — this is a narrative action, never a data leak).
10. **Hitos roster** (Victoria: *"lo que me divierte es que haya hitos en la noche que solo pasan a
    x hora"*), scheduled as 002/FR-30 "mini event" items:
    - **Ir a la feria** — a mini trade-fair slot; each team mans a stand 10 min and needs 3
      contacts/"intenciones de compra" from mentors and other teams.
    - **Conseguir tu primer cliente piloto** — a guest/mentor plays customer, only signs with
      whoever explains the product best.
    - **Hablar con un inversor** — a table with a fictional (or real, Picante/Talo) investor; 3 min
      per team to earn a second meeting. Distinct from "Inversor fantasma" above (#4) — scheduled
      and structured rather than a surprise walk-up; both are OQ-06 candidates, not yet compared
      against each other.
    - **Inscribir la empresa** — a red-tape window, a short absurd form, a stamp. Pure humor, zero
      platform cost.
    - **Salir en la prensa** — an organizer plays journalist, interviews teams who request it; the
      piece runs in the diario de la noche.
    - **Lanzar en público** — each team posts a product poster on a shared wall, voted with
      stickers (Product Hunt style). The clearest answer yet to #6's "something shared," but it's
      an informal cross-team ranking even though it never touches the jury (002/BR-13) — **needs
      Bernardo's explicit call** on whether that kind of social competitive pressure fits the
      event's no-leaderboard ethos.
    - **Conseguir una alianza** — sign an agreement with another team on an "alliance board." Open
      question: purely narrative/decision-log flavor, or does it unlock an actual mechanical
      effect (e.g. a shared channel)?
    - **Superar una crisis** — see #9.

**Dropped:**

11. **Mentor sombra.** Each team gets a mentor who shadows silently for an hour, then gives feedback
    on how they work, not the idea. Bernardo: *"mm weird"* — reading this as a kill, not a maybe,
    unless he says otherwise. (Also real mentor-hours: 1 hour × 10 teams is a meaningful ask of
    whoever's volunteering mentor time, if it does come back.)

### New constraint surfaced

- **Prize money, not credits.** Juan Ignacio Filips (country manager — company not yet confirmed
  in this thread, needs attribution before this goes in `event-facts.md`) said any prize needs to
  be real money, not an in-kind/credits package. Directly answers part of the original "BOTR
  reward" question: whatever BOTR's best-video prize (or any other side-quest prize) ends up being,
  it's cash.

### Open logistics / risk flags (not spec decisions, just don't lose them)

- **Cartelitos cost.** Victoria asked about printing placards/posters for ~40 people (likely for
  "Lanzar en público") — a production-budget question for the team to cost out directly, not a
  platform question.
- **Facilitation risk.** Victoria: *"igual para que esto salga bien tiene que estar muy organizado
  sino es papelón"* — the hitos roster (feria, inversor table, prensa corner) only works with tight
  staffing and timing. Worth a line in the spec as a feasibility risk distinct from whether the
  ideas themselves are good.
