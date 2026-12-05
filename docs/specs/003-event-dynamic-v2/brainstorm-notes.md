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
