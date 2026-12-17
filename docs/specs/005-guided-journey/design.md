# 005 Design

Satisfies FR-01 to FR-06.

## 1. Journey model (FR-02)

`agent/src/gtmlab_agent/journey.py` holds the step table and the pure function
`compute(snapshot, unlocked) -> list[Step]`. A DB fetch fills the snapshot; tests cover both.

| Step id | Page(s) | Done when (derived from saved data) |
| --- | --- | --- |
| `rules` | consigna | never gates; shown done once the team has any form version |
| `lab` | lab, producto, entregas | current form has `problem`, `icp` and `value_prop` |
| `validate` | encuestas | at least one `survey` or `interview` row |
| `launch` | metricas, mercado, canales, lanzar | at least one `launch` row |
| `cases` | casos | a launch exists and (one case resolved, or no case ever shown) |
| `cash` | caja, metricas | at least one `retro` row |
| `pitch` | demo, entregas, resumen | a workspace version with a deck |

Data further down the path implies the earlier steps are done (a team can launch without having run a survey), so a step is done when its own signal or any later gating step's signal holds. Status: walk the gating steps in order. Steps before the first incomplete one are `done`; that one
is `current`; later ones are `locked`. `rules` is open from the start and does not gate. A step
named in an override (or `*`) is reported as `current` with `override: true` when it would be
locked; it never counts as done by itself. Nothing is stored for progress, so it cannot drift.

A page owned by several steps opens when any owner is open (`entregas` belongs to `lab` because
checkpoint 1 is due early; `metricas` belongs to `launch` because launching redirects there).

## 2. Override (FR-05)

Migration `025_journey.sql`: `journey_unlock(id, team_id, step, reason, created_by, created_at)`,
append-only, step is a known id or `*`. RLS: teams read their own rows, staff read all, only
organizers insert.

- `GET /journey` (team): `{steps: [{id, status, override, locked_by_es, ...}]}`.
- `GET /organizer/teams/{team_id}/journey` (staff): the same view for any team.
- `POST /organizer/teams/{team_id}/journey/unlock` (organizer) `{step, reason}` -> 201 and one
  `audit_event` row (`kind = journey_unlock`).

## 3. Web (FR-01, FR-03, FR-04, FR-06)

- `web/lib/journey.ts`: types, the page-to-step map, copy for each tile (what to resolve, what
  unlocks it), side-quest list.
- `web/app/equipo/page.tsx`: the hub. Main path as large tiles (one column at 375 px, a grid at
  1440 px), "Misiones opcionales" row, footer line "El jurado decide...".
- `web/app/equipo/layout.tsx`: header keeps deadline, cash, messages (and Lanzar while the window is
  open and the step is unlocked). Tabs go; inside a section the header shows "Volver al inicio".
  A route guard shows a locked panel (what unlocks it, link back) for locked sections.
- Onboarding: a dialog of 4 screens, shown once per team (`localStorage`), re-openable from the hub.
  Remembering it client-side is enough: it has no effect on scoring.
- Staff: `components/staff/journey.tsx`, an "Avance" action in the team sheet.
- New small page `/equipo/alianzas` for the side quest (reads `GET /alliance`).

## 4. Tests

`test_005_journey.py`: derivation per step (new team, DEMO01-like data, monotone), override (one
step, `*`, reason required, 403 for team/mentor/juror, unknown team 404, audit row, append-only),
team isolation. Web: `tsc`, `lint`, `build`, screenshots at 375 and 1440 px.
