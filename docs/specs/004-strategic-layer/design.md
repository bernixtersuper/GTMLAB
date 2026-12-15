# 004 — Strategic layer: design

Status: **approved, built on main (PR #6, PR #46)** · Implements [requirements.md](requirements.md). Same architecture as 001/002: Next.js (browser calls the Python service directly with a bearer token), FastAPI service, one Postgres with row-level security (`db.scoped_tx`), config in `config/*.yaml` loaded at boot.

## 1. Roles and route map (BR-08, FR-12)

Token roles stay `team | juror | mentor | organizer` (`context.Role`). No schema change for login.

| Path (web) | Allowed roles | Guard |
| --- | --- | --- |
| `/` | anyone | Login. After `POST /auth/login`, route by role: `team` → `/equipo/lab` (the team shell redirects to `/vertical` if needed), `juror` → `/jurado`, `organizer`/`mentor` → `/staff`. Already logged in → same redirect. |
| `/vertical` | `team` | Full-screen picker. Redirects to `/equipo/lab` if a vertical exists. |
| `/equipo/*` | `team` | `TeamProvider`; redirects to `/vertical` when `GET /vertical` returns `vertical: null`. |
| `/jurado` | `juror`, `organizer` | Jury chat app. |
| `/staff` | `organizer` (write), `mentor` (read + messages) | Staff panel. |

Server-side guards are the source of truth (`auth.require`); the client guard only redirects. Role check in the browser: `lib/session.ts` `homeFor(role)`.

## 2. Data model (migrations 010, 011)

```sql
-- 010_vertical.sql (FR-01..04, BR-02)
create table team_vertical (            -- append-only; newest row per team wins
  seq bigserial primary key,
  team_id text not null references team(id),
  vertical_id text not null,             -- id from config/verticals.yaml
  chosen_by_role text not null check (chosen_by_role in ('team','organizer')),
  chosen_by text not null,               -- actor id
  reason text,
  created_at timestamptz not null default now()
);
-- RLS: select for juror/mentor/organizer/system or own team; insert: team for own team_id
-- (service also enforces "only once"), organizer for any team.

-- 011_achievements.sql (FR-05..09, BR-05)
create table achievement_award (        -- append-only; newest row per (team, achievement) wins
  seq bigserial primary key,
  team_id text not null references team(id),
  achievement_id text not null,
  action text not null check (action in ('award','revoke')),
  by_actor text not null,
  note text,
  created_at timestamptz not null default now()
);
-- RLS: select for juror/mentor/organizer/system or own team; insert: organizer only.
```

Automatic unlocks are **not stored**: computed on read from existing tables (NFR-01), so they can't drift from the data.

## 3. Config

### `config/verticals.yaml`

```yaml
version: 1
verticals:            # exactly 3 (BR-01); loader rejects any other count
  - id: a
    name_es: "Edtech"              # confirmed 2026-12-13 (OQ-01): edtech, fintech, salud y bienestar
    tagline_es: "…"
    description_es: "…"
    icon: graduation-cap           # lucide icon name
    accent: "#7c9cff"              # glow colour on the card (NFR-02)
    max_teams: null                # OQ-02
```

### `config/achievements.yaml`

```yaml
version: 1
branches:
  - {id: marketing, title_es: Marketing, description_es: "…", icon: megaphone}
  - {id: pitch, title_es: "Pitch y ventas", ...}
  - {id: numbers, title_es: "Números", ...}       # CAC, unit economics
  - {id: research, title_es: Research, ...}
achievements:
  - id: mkt-first-channel
    branch: marketing
    title_es: "Primer canal"
    description_es: "…"
    how_es: "Elegí al menos un canal en el Lab."
    requires: []
    rule: {kind: channels, min: 1}       # automatic
  - id: mkt-content
    branch: marketing
    requires: [mkt-first-channel]
    rule: {kind: staff}                  # awarded by staff (BOTR reel side quest)
```

Automatic rule kinds (all pure functions over one team's rows, `achievements.py`):

| kind | params | true when |
| --- | --- | --- |
| `channels` | `min` | current form has ≥ min channels |
| `form_fields` | `fields: [...]` | every listed form field is set in the current form |
| `form_versions` | `min` | ≥ min form versions |
| `decisions` | `min`, `with_evidence: bool`, `kind?` | ≥ min decisions (optionally citing evidence / of a kind, e.g. `pivot`) |
| `case_resolutions` | `min` | ≥ min resolved cases |
| `hypotheses_resolved` | `min` | ≥ min hypotheses whose latest status is validated or invalidated |
| `main_bet` | — | a main bet is set |
| `retros` | `min` | ≥ min launch retros |
| `workspace_fields` | `fields: [...]` | listed workspace fields are non-empty (e.g. `pitch`, `landing_url`, `deck`) |
| `launches` | `min` | ≥ min launches |
| `staff` | — | latest `achievement_award` row is `award` |

State per node: `unlocked` (rule true and every `requires` unlocked), `available` (requires unlocked, rule false), `locked`. `progress {current, target}` for count rules. Specialisation (BR-06): branch with the most unlocked nodes; null on tie or zero.

## 4. API (all JSON, Spanish error `detail`)

### Verticals

| Method & path | Roles | Body → Response |
| --- | --- | --- |
| `GET /verticals` | any | → `{verticals: Vertical[]}` where `Vertical = {id, name_es, tagline_es, description_es, icon, accent, full: bool}` |
| `GET /vertical` | team | → `{vertical: Vertical \| null, chosen_at: string \| null}` |
| `POST /vertical` | team | `{vertical_id}` → 201 `{vertical, chosen_at}`. 404 unknown id, 409 already chosen, 409 full |
| `POST /organizer/teams/{team_id}/vertical` | organizer | `{vertical_id, reason}` → 201 `{vertical, chosen_at}` |
| `POST /organizer/verticals/reload` | organizer | → `{verticals: n}` |

### Achievements

```ts
type AchievementTree = {
  branches: {id: string; title_es: string; description_es: string; icon: string}[];
  nodes: {
    id: string; branch: string; title_es: string; description_es: string; how_es: string;
    requires: string[]; kind: "auto" | "staff";
    state: "unlocked" | "available" | "locked";
    unlocked_at: string | null;          // award time for staff nodes; null for auto
    awarded_by: string | null; note: string | null;
    progress: {current: number; target: number} | null;
  }[];
  specialization: string | null;          // branch id
  unlocked_count: number;
};
```

| Method & path | Roles | Response |
| --- | --- | --- |
| `GET /achievements` | team | `AchievementTree` (own team) |
| `GET /jury/teams/{team_id}/achievements` | juror, mentor, organizer | `AchievementTree` |
| `GET /organizer/achievements` | organizer, mentor | `{branches, achievements: [{id, branch, title_es, kind}], teams: [{team_id, name, vertical_id, unlocked: string[], specialization, unlocked_count}]}` |
| `POST /organizer/teams/{team_id}/achievements/{achievement_id}/award` | organizer | `{note?}` → 201 `AchievementTree`. 404 unknown, 400 if node isn't `staff` |
| `POST /organizer/teams/{team_id}/achievements/{achievement_id}/revoke` | organizer | `{note?}` → 201 `AchievementTree` |
| `POST /organizer/achievements/reload` | organizer | → `{achievements: n}` |

### Team lists (extended)

`GET /jury/teams` and `GET /organizer/teams` each item gains `vertical_id: string | null`, `specialization: string | null`, `unlocked_count: number`.

### Jury chat (FR-11)

Existing: `POST /jury/teams/{team_id}/ask {question}` → SSE events `token {text}`, `tool_start {name}`, `tool_end {name, ok}`, `error {message}`, `done`. `GET /jury/teams/{team_id}/brief`.

New: `GET /jury/teams/{team_id}/thread` (juror, organizer) → `{messages: [{role: "user" | "assistant", text: string, tools: string[]}]}` read from the LangGraph checkpointer for `jury:<actor>:<team>`; tool-result turns are folded into the preceding assistant message's `tools`. Works with the agent paused (no LLM call).

New tool for the Q&A graph: `get_achievements` (read-only, same team scope) so jurors can ask about specialisation.

### Removed (FR-10)

`/coach/chat`, `/coach/thread`, `coach/` package, `prompts/coach.md`, the `coach-socratic` eval suite (and `voseo` cases that target the coach). The `decision.author='agent'` and `source='chat'` values stay valid in the schema (append-only history), but no code path writes them anymore.

## 5. Web

| File | Owner | Notes |
| --- | --- | --- |
| `app/page.tsx` | team web | Login for all roles; route via `homeFor(role)` |
| `lib/session.ts` | team web | `homeFor`, `requireRole(roles)` hook |
| `app/vertical/page.tsx`, `components/vertical-card.tsx` | team web | 3 cards, pointer-follow radial glow (CSS vars `--x/--y` set on `pointermove`), tilt ≤ 6°, accent from config, confirm dialog, reduced-motion fallback |
| `app/equipo/layout.tsx`, `lib/team.tsx` | team web | Remove agent drawer + Bot button; add vertical chip; add "Logros" tab; redirect to `/vertical` |
| `app/equipo/logros/page.tsx`, `components/achievement-tree.tsx` | team web | Tree by branch (columns on desktop, stacked on mobile), node states, progress, toast on new unlock (localStorage seen set) |
| `app/jurado/*`, `components/jury/*`, `lib/jury.ts` | jury web | ChatGPT-style: left sidebar teams, main thread with streaming via `fetch` + SSE parsing, markdown-ish rendering, suggested prompts, right panel (brief, vertical, achievements, timeline link, deck) |
| `app/staff/*`, `components/staff/*`, `lib/staff.ts` | staff web | Teams table, award/revoke dialog, vertical override, send message, agent switch + spend; mentor read-only |
| `components/agent-chat.tsx`, `app/equipo/agente/` | team web | Deleted. Streaming helpers worth keeping move to `lib/sse.ts` (shared with jury) |

## 6. Tests

- `test_004_fr02_vertical_once`, `test_004_fr04_override_appends`, `test_004_br09_team_cant_read_other_vertical`.
- `test_004_fr06_auto_unlock_deterministic`, `test_004_fr06_requires_gate`, `test_004_fr07_award_staff_only`, `test_004_fr07_revoke`, `test_004_br06_specialization_tie_is_null`.
- `test_004_fr10_coach_removed` (404).
- `test_004_fr11_thread_roundtrip` (fake LLM).

## 7. Changelog

- 2026-12-15: status synced with `main`. Migrations 010 and 011, the routes in §4 and the web files in §5 exist; `components/agent-chat.tsx` and `app/equipo/agente/` are gone and `lib/sse.ts` is shared with the jury chat. Tests listed in §6 exist, plus `test_004_fr11_*` for the thread fold and the `get_achievements` tool. The Logros tree redesign is #77.
