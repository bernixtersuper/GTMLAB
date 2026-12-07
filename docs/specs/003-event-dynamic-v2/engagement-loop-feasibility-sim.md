# Engagement loop feasibility — a time simulation (draft, not decided)

Status: **simulation / estimate**, not a requirement and not a schedule change. Every duration
below is Bernardo's or Claude's reasonable guess, not a measurement — flagged as such throughout.
Treat this as a feasibility check for the side-quest/hito roster in `brainstorm-notes.md`'s
2026-12-06 thread, to validate (or correct) at the dry run (`hoja-de-ruta-gtm-lab.md` F1, 15–16/12).
`hoja-de-ruta-gtm-lab.md` already names the risk this file checks: *"El mayor riesgo de formato es
que no entre todo en 12 horas de noche."*

## 1. The fixed backbone (main quest, from `config/schedule.yaml`)

| Block | Window | Duration | What's mandatory in it |
| --- | --- | --- | --- |
| Apertura | 20:00–20:30 | 30 min | Consigna, reglas, demo del Lab (003/§6) |
| Ideación | 20:30–22:30 | 120 min | Category pick (003/FR-01), idea, business model, marketing strategy, launch 1 |
| **Cierre L1 / CP1** | 22:30 | — | Deadline: launch 1 closes, Checkpoint 1 (ICP y beachhead) due |
| Cena y ronda de mentores | 23:00–00:00 | 60 min | Dinner (the only scheduled meal) + informal mentor access |
| Iterar | 00:00–01:30 | 90 min | Read launch 1 traction, resolve the required case (002/FR-04), adjust form, prep launch 2 |
| **Cierre L2 / CP2** | 01:30 | — | Deadline: launch 2 closes, Checkpoint 2 (encuesta y aprendizajes) due |
| Pivot, sub-entregas y descanso | 02:00–04:30 | 150 min | Pivot/persevere call, sub-deliverables — "descanso" is explicitly named in the block, i.e. optional rest already competes with work here |
| **Cierre L3 / CP3** | 04:30 | — | Deadline: launch 3 closes (Lab closes), Checkpoint 3 (pivotear o perseverar) due |
| Armado del pitch | 04:30–06:00 | 90 min | Deck assembly, rehearsal, at the night's lowest-energy hour |
| Pitches | 06:00–07:30 | 90 min | Fixed: 10 teams × ~8 min (003/NFR-01) |
| Deliberación y premiación | 07:30–08:00 | 30 min | Fixed, audience |

**Gap found:** nothing in `schedule.yaml` covers food after 00:00 — one dinner at 23:00, nothing for
a 12-hour overnight that ends at 08:00 (landing's `eventFacts` says doors are 19:00–10:00, so people
are there even later). Worth confirming a breakfast/snack plan exists outside this file, because it
isn't in the one place that's supposed to be the single source of truth for event timing (002/BR-12).

## 2. Flex-time budget: where could side quests/hitos actually fit?

Estimating the main-quest-required time per block (my call, not measured) to see what's left over:

| Block | Duration | Est. main-quest load | Est. flex | Why |
| --- | --- | --- | --- | --- |
| Apertura | 30 min | 30 min | **0 min** | Pure listening |
| Ideación | 120 min | ~105 min | **~15 min** | A team from zero building an idea, model and strategy in 2h is already tight |
| Cena y mentores | 60 min | ~25 min (eating) | **~35 min** | The best social window: people are up, mingling, not heads-down |
| Iterar | 90 min | ~65 min | **~25 min** | Required case resolution + form update; "sale fácil" once data exists (brainstorm-notes, 2026-12-05) |
| Pivot/descanso | 150 min | ~70 min | **~80 min** | The longest block by far, and the only one that names rest as part of its own purpose |
| Armado del pitch | 90 min | ~75 min | **~15 min** | 4:30am deck assembly is the night's hardest hour, little room to spare |
| Pitches / premiación | 120 min | 120 min | **0 min** | Fixed, sequential |

**Total estimated flex across the whole night: ~170 minutes (~2h50), almost all of it concentrated
in the cena block and the pivot/descanso block.** Everywhere else, side-quest time is really
borrowed from either sleep or from the main quest's own margin.

## 3. Three team simulations

### Team A — "Lo justo" (main quest only, zero side quests)

Uses none of the ~170 min flex budget. Trivially feasible — this is the floor, and it's the team
that just follows §6's consigna script. No risk here; included only as the baseline.

### Team B — "Equipo con onda" (main quest + the 4 best-liked ideas from the 2026-12-06 thread)

Picks: Content/BOTR reel (15 min), Lanzar en público poster (5 min), Consultor pago (10 min),
Clientes de carne y hueso if an organizer sends one their way (10 min) = **40 min total.**

| Block | Flex available | Side-quest time used | Running balance |
| --- | --- | --- | --- |
| Cena | 35 min | Lanzar en público (5) + start of reel filming (10) | +20 min spare |
| Iterar | 25 min | Consultor pago (10) | +15 min spare |
| Pivot/descanso | 80 min | Clientes de carne y hueso (10) + finish/post reel (5) | +65 min spare, plenty left for actual rest |

**Verdict: comfortably feasible**, with real rest time left over. This is probably close to what
most teams will actually do, and it's a healthy sign for the main quest / side quest split (BR-08)
— engaged without being a grind.

### Team C — "Completionista" (every main-quest step + every proposed side quest/hito, once each)

Full roster and my best-guess team-side time cost for each (organizer prep time is separate, §5):

| Idea | Est. team time | Type |
| --- | --- | --- |
| Content/BOTR reel | 15 min | self-paced |
| Lanzar en público (poster) | 5 min | self-paced |
| Inscribir la empresa | 5 min | self-paced, station |
| Consultor pago | 10 min | station |
| Conseguir una alianza | 15 min | needs a counterpart team, coordination overhead |
| Ir a la feria | 10 min | self-hosted, naturally parallel |
| Clientes de carne y hueso | 10 min | organizer-triggered, staggered |
| Inversor fantasma | 5 min | organizer-triggered, staggered |
| Hablar con un inversor | 5 min | station |
| Conseguir tu primer cliente piloto | 10 min | station |
| Salir en la prensa | 8 min | opt-in, station |
| Competidor sorpresa | 15 min | reactive case |
| Sabotaje legal (launching it) | 2 min | self-paced, once |
| Superar una crisis (if targeted) | 5 min | reactive, once |
| Slide sorpresa personalizada | 5 min | mostly organizer-side prep, little team cost |
| Pitch inverso | 2 min | self-paced, quick |
| **Total** | **~127 min** | |

Against ~170 min of flex, that's **~75% of the whole night's slack**, leaving roughly **40 minutes**
of true margin across the entire event if literally everything above goes perfectly, with zero
queueing. In practice it won't be perfect — see §4. 127 of 170 is tight but not impossible: a
highly motivated team *could* do all of it, at the cost of basically giving up on the "descanso"
part of the pivot block and running every spare minute of cena.

**Verdict: feasible for one team acting alone, but the real constraint isn't this team's own
schedule — it's whether the organizers can physically serve this team (and 9 others) at the same
few "station" hitos inside the same narrow flex windows.** That's §4.

## 4. The real bottleneck isn't team time, it's organizer throughput

The flex-time math above assumes each station hito is available on demand. It isn't — a few of
these ideas need one specific human (an investor, a "cliente piloto," a consultant, a journalist)
serving up to 10 teams inside the same ~115 minutes of real flex (cena + pivot/descanso combined).
Multiplying each station's per-team time by 10 teams shows which ones break with just one person:

| Hito | Per-team time | × 10 teams | Fits in ~115 min flex with 1 actor? | Recommendation |
| --- | --- | --- | --- | --- |
| Hablar con un inversor | 5 min | 50 min | Tight but fits | 1 table works; 2 tables is safer |
| Conseguir tu primer cliente piloto | 10 min | 100 min | **No** — eats the whole flex budget alone | Needs ≥2 simultaneous "clientes," or accept it's opt-in/self-selecting |
| Consultor pago | 10 min | 100 min | **No**, same problem | Needs ≥2 desks, or accept self-selection |
| Salir en la prensa | 8 min | 80 min if all 10 did it | Opt-in by design — only teams who ask | Fine as-is, it's naturally rate-limited |
| Ir a la feria | 10 min | n/a | Self-hosted, all 10 teams run their own stand **in parallel** | No bottleneck — it's the one hito that scales for free |
| Clientes de carne y hueso / Inversor fantasma | 5–10 min | — | Staggered across the whole night, not confined to one window | No bottleneck if organizers spread visits out rather than batching them |

So the actual design question for Bernardo isn't "is there enough time" — there mostly is — it's
**"do we staff two parallel actors for the cliente-piloto and consultor roles, or do we let BR-08's
own logic do the rate-limiting and accept that not every team gets to every station hito?"** The
second option costs nothing and matches the side-quest philosophy already written down (not
everyone does everything); the first costs two more volunteers briefed and on-site.

## 5. Build-cost ledger: coding vs. people-time

| Idea | New code needed | Est. dev effort | People/ops needed |
| --- | --- | --- | --- |
| Clientes de carne y hueso | None (logged via existing 002/FR-19 manual decision entry) | 0 | Recruit + brief volunteers, one script per team |
| Inversor fantasma | None | 0 | 1 organizer in character |
| Ir a la feria | None (schedule.yaml `event` item) | 0 | Space + enough mentors/other teams circulating |
| Conseguir tu primer cliente piloto | None | 0 | 1–2 recruited "clients" |
| Hablar con un inversor | None | 0 | 1–2 people at a table (real or Picante/Talo) |
| Inscribir la empresa | None | 0 | 1 person + a stamp prop |
| Salir en la prensa | None | 0 | 1 organizer as journalist |
| Conseguir una alianza | None (a physical board) | 0 | A board, no staffing |
| Competidor sorpresa | Content only — a case template through existing 002/FR-03 | ~1–2 hrs writing, 0 new engine code | 1 organizer to trigger it |
| Sabotaje legal + Superar una crisis | Same as above, paired template | ~2 hrs writing + guardrail rules | Organizer moderation before anything posts |
| Slide sorpresa personalizada | None — organizers already have the data (001/FR-11, FR-14) | 0 | ~10 min organizer prep per team (~100 min staff time total) |
| Content/BOTR link field | Already specced, 003/FR-06, one field | ~1–2 hrs | BOTR's own judging, external |
| Consultor pago (platform variant) | Extends 002/FR-13's interview cap + a BR-06-style price formula | ~1–2 days | None, if kept pure-platform |
| Consultor pago (human variant) | None | 0 | 1 recruited subject-matter expert for the night |
| Lanzar en público | None, if physical (corkboard + stickers) | 0 | A wall + stickers |

**Total new engineering: roughly 1–2 days, almost entirely the consultor-pago platform extension —
and that's only needed if Bernardo picks the platform variant over the human-expert variant.**
Everything else in this whole roster is zero new code, reusing schedule.yaml, FR-03, FR-13, FR-19,
or FR-11/14 as they already stand. The real cost of this roster is **people**: an estimated 10–15
volunteer roles to brief and place for one night (cliente(s) piloto, consultor, periodista,
inversor(es), clientes de carne y hueso, feria attendees/mentors), not engineering hours.

## 6. What this means

- **Feasible as designed.** A team that wants to do everything can, with ~40 min of margin and
  essentially no rest — but BR-08 doesn't require anyone to do everything, so this is a ceiling
  check, not an expectation. Most teams will land closer to Team B.
- **The schedule itself doesn't need to change.** The cena and pivot/descanso blocks already carry
  enough slack for a healthy side-quest layer, as long as station hitos don't all compete for the
  same single actor.
- **Staffing, not code, is the open risk.** Decide now whether cliente-piloto and consultor get a
  second parallel person each, or whether self-selection is the accepted answer.
- **No breakfast/snack window exists in `schedule.yaml`** for the 06:00–10:00 tail — confirm this
  is handled outside the file, or add it, so 002/BR-12's "single source of truth for every time in
  the night" actually holds.
- Validate all of the above at the dry run (`hoja-de-ruta-gtm-lab.md` F1, 15–16/12) with real
  timings, not these estimates.

## 7. Open decisions this leaves for Bernardo

- Cliente-piloto and consultor pago: one actor each (accept self-selection) or two (avoid the
  queue)?
- Consultor pago: platform mechanic (1–2 dev days) or human-only (zero code, one recruited expert)?
- Confirm the breakfast/snack plan for the 06:00–10:00 tail, and whether it belongs in
  `schedule.yaml`.
- Everything else in §5 ("None" / 0 hrs rows) is ready to greenlight on pure ops terms — no
  engineering blocker.
