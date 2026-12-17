# 005 Guided journey: hub, main-quest path, side quests, onboarding, staff override

Status: built on `main` (#103, PR #112; rules gate, unlock animation and revisiting: #133, PR #134). Owner decisions of 17 Dec recorded from epic #102.

## Context

Testers of the team app (`/equipo`) got lost: ten top-level tabs and a header full of controls,
with no signal about where to start or what comes next. Feedback (epic #102): sequential sections,
optional side quests inside the sequence, "que se la rebusquen" to learn what an ICP is, and a clear
80/20 human/AI message.

## Owner decisions (epic #102, 17 Dec)

- **D-01 Human decides.** The jury decides who performed best. The lab and the AI help and guide,
  never final (consistent with ADR-0004). It must be clear on every screen.
- **D-02 Sequential path.** A section is done when the team saves or submits it. Staff can override.
  Side quests stay optional and always open. Order follows the main quest in
  `../003-event-dynamic-v2/side-quest-roster.md` §1.
- **D-03 Que se la rebusquen.** Onboarding and steps point at what to figure out (ICP, beachhead)
  and never give a definition.
- **D-04 Home screen.** A hub with every section, like a TV home screen, plus a short onboarding.

## Requirements

| ID | Pri | Requirement |
| --- | --- | --- |
| FR-01 | M | **Hub.** `/equipo` is a home screen with one large tile per section. Each tile shows its status (`locked`, `current`, `done`) and a one-line "qué tenés que resolver acá". Entering a tile opens the section with minimal chrome and a "Volver al inicio" link. The 10-tab nav is removed; the header keeps time to next deadline, cash and messages. |
| FR-02 | M | **Guided path.** Main-quest steps in order: Reglas, Lab (idea, ICP, producto), Validar (encuestas, entrevistas), Lanzar y mercado, Casos, Caja, Pitch. A step unlocks when the previous one is done. **Reglas gates: Lab stays locked until the team presses "Ya leí las reglas" (a server-side `rules_read` event, idempotent); a team with later data counts as having read them.** Completion is derived server-side from data the team already saved. A locked tile says what unlocks it. |
| FR-03 | M | **Side quests.** Social, Alianzas, Logros and Decisiones are always open, in a separate row "Misiones opcionales". The other side quests of roster §2 (consultor, slide sorpresa, diario de la noche, fuck-up night) are run by staff or by the cases engine and have no team page. |
| FR-04 | M | **Onboarding.** On the first visit only, 3 to 4 short screens: the path, the side quests, that the jury decides and the AI and lab only guide, and what to figure out (ICP, beachhead) without definitions. Dismissable; re-openable from the hub. |
| FR-05 | M | **Staff override.** An organizer can unlock one step, or all steps, for a team from the staff panel. Server-side, append-only, with a reason, and written to the audit log. |
| FR-07 | M | **Unlock animation.** When a step changes from `locked` to `current` (detected client-side against the last journey state in localStorage; the first load stores state without animating), the hub plays a slow animation (about 1.2 to 1.8 s) on that station and tile: the lock opens, the station fills with its section colour, the line draws in from the previous station, and an aria-live "Se desbloqueó: <paso>" announcement shows. Once per unlock. Off the hub, a toast "Se desbloqueó <paso> →" links to the hub. With `prefers-reduced-motion` the state changes instantly and the announcement still shows. |
| FR-08 | M | **Revisiting is expected.** Unlocking in order does not mean earlier steps are finished. The Reglas copy has a section "Vas a volver a pasos anteriores" (up to 3 launches; between them teams go back to Validar, Lab and Lanzar to pivot or persevere). In the hub, Lab, Validar, Lanzar y mercado and Casos are marked recurring; once the next launch window opens (`next_launch_no` 2 or more) their done stations show "Ronda n/3" (and a repeat badge on the station corner at all times) and the hero card keeps the pending step with a secondary line "Lanzamiento 2: revisá tu Lab y relanzá"; with nothing pending the revisit becomes the hero. Done stations keep their section icon on a solid section-colour fill, with a small check badge on the bottom-right corner and no visible "Listo" (sr-only only) and show a hover affordance. Onboarding screen 1 says the path loops for each launch. |
| FR-06 | S | **Human decides on screen.** The hub and the staff override panel state that the jury decides and the AI only guides. |

## Non-functional and constraints

- C-01: product copy in Rioplatense Spanish with voseo; specs and code in English.
- C-02: no change to engine behaviour. Team isolation stays server-side (RLS, `scoped_tx`).
- C-03: layouts work at 375 px and 1440 px.
- C-04: locks guide navigation, they do not guard the write endpoints. A team can still save to a
  locked section through the API; that is deliberate (a lock must never block a deadline-driven
  submission) and it keeps engine and checkpoint behaviour untouched.

## Acceptance criteria

- A new team (`EQ1A2B`) sees onboarding, then a hub where only Reglas is open. "Ya leí las reglas"
  unlocks Lab, with the unlock animation (FR-07). Saving the
  Lab form (problem, ICP, value proposition) unlocks Validar; a survey or interview unlocks Lanzar,
  and so on down the path.
- `DEMO01` (has data) sees the steps its data satisfies as done.
- An organizer unlocks a step or all steps for a team; the response and the audit log record who,
  when, which step and why. Teams and non-organizer staff get 403.

## Out of scope

Rubric criteria (separate ticket), engine tuning, deploy, jury and staff panels beyond the override.
