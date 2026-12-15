# 004 — Strategic layer: verticals, achievements, roles and views

Status: **approved to build by Uriel 2026-12-08; built on main (PR #6, merged 2026-12-11)** (OQs marked `(default, confirm)` stay as defaults) · Owner: Uriel · Target: same calendar as 001–003 (feature freeze 14 Dec, dry run 15–16 Dec, event 18–19 Dec)

Builds on [001](../001-gtm-lab-agent/requirements.md), [002](../002-startup-cases-and-workspace/requirements.md) and [003](../003-event-dynamic-v2/requirements.md) (PR #5, merged). IDs here are new and permanent; earlier IDs are cited as `002/BR-13`.

## 1. Purpose

Three changes agreed on 2026-12-08:

1. **Strategy over form-filling.** Teams can lean into a GTM specialisation (marketing, pitch and sales, unit economics, research) and get **recognition** for it through an optional achievements tree. This gives 003/BR-08's side quests a visible home and gives the jury a quick read of where each team put its effort.
2. **Verticals.** The competition runs in exactly **3 verticals** (edtech, fintech, salud y bienestar — confirmed 2026-12-13, §6 OQ-01). A team starts by choosing one from a 3-card picker.
3. **No team chatbot.** Teams already have their own AI tooling. The team-facing coach (001 FR-02–FR-05 chat path, ADR-0005) is removed. The LLM stays **for the jury only**, as a full-screen chat over the teams' logged data.

It also fixes the role model and the view each role gets, keeping access-code login.

## 2. Actors and roles

| Role (UI name) | Token role | Logs in with | Lands on |
| --- | --- | --- | --- |
| Competitor (equipo) | `team` | One shared code per team | `/vertical` until a vertical is chosen, then `/equipo/lab` |
| Juror (jurado) | `juror` | Personal code | `/jurado` |
| Staff (organización) | `organizer` | Personal code | `/staff` |
| Staff, read-only (mentor) | `mentor` | Personal code | `/staff` (read-only) |

## 3. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | **Exactly 3 verticals**, defined in versioned config (`config/verticals.yaml`) and editable without a redeploy. Names confirmed 2026-12-13: edtech, fintech, salud y bienestar (OQ-01). |
| BR-02 | A team chooses its vertical **once**, before using the Lab. Only staff can change it afterwards; every change is kept (append-only). |
| BR-03 | **Achievements are recognition only.** They never change cash, the market, cases, launches or any engine input, and never add jury points (extends 003/BR-08, 001/ADR-0004). |
| BR-04 | Achievements reverse 002 §9's "no points or badges" for this one feature, on purpose. They stay **private per team**: a team sees only its own tree; jurors and staff see every team's. No ranking is shown to teams (002/BR-13 still holds for teams). |
| BR-05 | An achievement unlocks either **automatically**, from a deterministic rule over the team's own logged data (same data, same result; never an LLM), or **by staff award** for in-person side quests and timed events (003 hitos). Awards are append-only and cite who awarded them and why. |
| BR-06 | The achievements tree has **branches** (specialisations). Inside a branch, a node can require an earlier node. A team's **specialisation** is the branch with the most unlocked nodes (ties: none shown). |
| BR-07 | **No team-facing LLM.** Teams never chat with an agent. The LLM is used only in jury views (brief and Q&A), behind the existing kill switch and spend cap (001/NFR-07). |
| BR-08 | Login stays **access-code only** (001/FR-01, FR-10). No accounts, passwords or e-mail. |
| BR-09 | Team isolation (001/BR-06) covers verticals and achievements: a team token can't read another team's vertical or achievements. |

## 4. Functional requirements (FR)

| ID | Pri | Requirement | Acceptance criteria |
| --- | --- | --- | --- |
| FR-01 | M | **Vertical config.** `config/verticals.yaml` lists 3 verticals: id, name, tagline, description, icon, accent colour, optional team cap. Loaded at boot; organisers can reload it. | Changing a name and reloading shows the new name in the picker without a redeploy. |
| FR-02 | M | **Vertical picker.** A team without a vertical sees a full-screen picker with 3 cards before any tab. Cards react to the pointer with a shine/glow that follows the cursor, like choosing a power-up in a game. Choosing asks for confirmation ("es para toda la noche") and is final. | A new team is redirected to the picker from every `/equipo/*` page. After choosing, it lands on the Lab and can't choose again (API returns 409). Works by touch on a 375 px phone. |
| FR-03 | M | **Vertical visible.** The team's vertical shows in the event bar, in the jury view and in the staff view. | Juror opening a team sees its vertical. |
| FR-04 | S | **Staff override** of a team's vertical, with a reason. | Override is stored as a new row; the old choice is kept. |
| FR-05 | M | **Achievements config.** `config/achievements.yaml` defines branches and nodes: id, branch, title, description, how to get it (Spanish), `requires` (earlier node ids), and an unlock rule: `staff` or an automatic rule kind with parameters. | Adding a node to config and reloading shows it in every tree. |
| FR-06 | M | **Automatic unlocks**, evaluated on read from the team's data (decisions, case resolutions, hypotheses, retros, form versions, workspace, launches). An automatic node unlocks only if its `requires` are unlocked. | Seeded team with 3 decisions citing evidence unlocks the matching node; re-reading twice returns the same set. |
| FR-07 | M | **Staff awards.** Staff (organiser) award a `staff` node to a team with an optional note. Awarding twice is a no-op. Awards can be revoked (append-only revocation row). | Award appears in the team's tree within 10 s (polling, 002/NFR-07). Mentor and juror tokens get 403. |
| FR-08 | M | **Team achievements view.** A "Logros" tab shows the tree by branch: unlocked, available (requirements met) and locked nodes, how to get each, and the team's specialisation. A newly unlocked node is announced once (toast). | Team sees only its own tree. |
| FR-09 | M | **Jury and staff achievements view.** Per team: unlocked nodes and specialisation, marked "reconocimiento, no puntaje". Staff also see an overview of every team by branch, for recognition at the closing. | Juror sees the label; nothing from achievements appears in any scoring field. |
| FR-10 | M | **Remove the team chatbot.** Delete the team agent drawer, `/equipo/agente`, the coach endpoints (`/coach/*`), graph, prompt and coach-only evals. Decisions, cases and submissions keep their manual forms (001/FR-19). | No team page offers a chat. `POST /coach/chat` returns 404. `make test` green. |
| FR-11 | M | **Jury chat, full screen.** `/jurado` is a chat app like ChatGPT/Claude: a sidebar of the 10 teams (name, vertical, specialisation), a conversation per juror × team in the main pane with streamed answers and tool activity, a composer, suggested first questions, and a side panel with the team's brief, vertical, achievements and links to its timeline and deck. Past messages reload when reopening a team. | Juror asks "¿por qué pivotearon?" on team 3, reloads the page and sees the conversation. With the agent paused, the chat says so and the side panel still works. |
| FR-12 | M | **Login routing by role.** One login screen for every role; after login each role goes to its home (§2). A token can't open another role's area (server 403, client redirect). | `JUR001` lands on `/jurado`; `EQ1A2B` on `/vertical` or `/equipo/lab`; `ORG001` on `/staff`. |
| FR-13 | M | **Staff view.** `/staff`: teams table (vertical, open cases, last activity, achievements count, specialisation), award achievements, override vertical, send a staff message (002/FR-32), and the agent kill switch with spend (001/FR-17). Mentors see the same read-only, plus messaging. | Organiser awards a node and sends a message from this page. |
| FR-14 | M | **10 teams in the dev seed** (003/BR-01). | `make seed` creates 10 teams. |

## 5. Non-functional requirements (NFR)

| ID | Pri | Category | Requirement |
| --- | --- | --- | --- |
| NFR-01 | M | Determinism | Automatic unlock rules are pure functions of stored data (CLAUDE.md non-negotiables). |
| NFR-02 | M | Visual design | Follows 002/NFR-01 (dark, neutral, yellow brand mark only). The picker's glow may use each vertical's accent colour; motion ≤ 300 ms and respects `prefers-reduced-motion`. |
| NFR-03 | M | Mobile | Picker and Logros tab usable on 375 px. Jury chat targets laptop first, usable on tablet. |
| NFR-04 | M | Cost | Removing the coach removes most LLM spend. Jury chat stays on Haiku 5.5 (001/FR-14) within the USD 100 cap. |
| NFR-05 | M | Localization | All UI copy in Rioplatense Spanish with voseo. |

## 6. Open questions (OQ)

| ID | Question | Default | Blocks |
| --- | --- | --- | --- |
| OQ-01 | Names of the 3 verticals? | **Resolved 2026-12-13 (Bernardo):** edtech, fintech, salud y bienestar — chosen over AI, which cuts across every vertical rather than being its own customer segment. `config/verticals.yaml` updated. | FR-01 copy only |
| OQ-02 | Cap teams per vertical? | No cap (`max_teams: null`) `(default, confirm)`. | FR-02 |
| OQ-03 | Final branch list and nodes? | Marketing, Pitch y ventas, Números (CAC/unit economics), Research; ~4 nodes each, mix of automatic and staff `(default, confirm with Bernardo against 003 hitos)`. | FR-05 |
| OQ-04 | Do jurors get a cross-team chat ("compará los equipos 2 y 5")? | No: one conversation per team for now `(default, confirm)`. | FR-11 |
| OQ-05 | Rubric scoring in the jury view (003/FR-02–FR-04)? | Next step after 003 is merged; not in this spec. | — |

## 7. Out of scope (W)

- Perks or in-game effects from achievements (BR-03).
- Showing other teams' achievements or any ranking to teams.
- Personal logins per team member.
- The market engine itself (fronts 1–2, 003/A-01).

## 8. Changelog

- 2026-12-08: first draft from Uriel's 2026-12-08 decisions: chatbot removed for teams, kept for jury as a full-screen chat; 3 verticals with a power-up style picker; achievements as recognition only; access-code login kept.
- 2026-12-13: resolved OQ-01. Verticals named edtech, fintech, salud y bienestar (BR-01); `config/verticals.yaml` updated with real name/tagline/description/icon per vertical.
- 2026-12-15: synced with `main`. PR #6 (merged 2026-12-11) built every FR: FR-01 to FR-07, FR-09 to FR-11 have tests `test_004_*`, FR-13 has one (`test_004_fr13_mentor_reads_panel_but_cannot_switch_agent`) and FR-14 is the 10-team `agent/scripts/seed_dev.sql`; the web parts (the picker in `web/app/vertical`, FR-08 in `web/app/equipo/logros`, FR-12 in `web/lib/session.ts` `homeFor`, FR-13 in `web/components/staff`) are verified in code only, with no automated test. FR-10 is confirmed: `/coach/*` returns 404, no `coach` code or prompt remains, and `evals/` keeps `classifier`, `injection` and `voseo`. OQ-02 stays as no cap (`max_teams: null` in `config/verticals.yaml`). OQ-03 closed: `config/achievements.yaml` has 4 branches and 22 nodes, aligned with the 003 roster (003 FR-20). OQ-04 stays as one conversation per team; there is no cross-team chat. OQ-05 closed: rubric scoring was built in 003 (FR-02 to FR-05, PR #44). The Logros tree redesign is open as #77. Dropped here: the team coach, which also retires 001 FR-02, FR-03, FR-08 and FR-17 and plan T-09 (knowledge base).
