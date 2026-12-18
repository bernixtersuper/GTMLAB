# 006: Galería

Status: **built on `main` (#121, PR #126)** · Part of #102 · Owner request, 17 Dec: a place where every participant can inspect the videos and pitches teams published and react with predefined SVG reactions.

Spec 005 (guided journey, PR #112) is on `main` now; this stayed a separate short spec, and the entry point in FR-08 is a hub side quest. IDs here are permanent; earlier IDs are cited as `003/BR-10`.

## 1. Business rules (BR)

| ID | Rule |
| --- | --- |
| BR-01 | **Closed during play.** The gallery is closed by default so teams don't copy each other. Staff open it ("Abrir galería") at the end of the night or after the event, and can close it again. |
| BR-02 | **Staff see it anytime.** Jurors, mentors and organizers can browse it while it is closed. Only the organizer flips the switch. |
| BR-03 | **Only what was published.** The gallery lists a team's social posts (already public to all teams, 003/BR-10) and its pitch, only after the team publishes it. Drafts, workspace notes, form data and a deck that was uploaded but not published never appear. Other team data stays isolated server-side (001/BR-06). |
| BR-04 | **Fixed reactions.** Six predefined reactions drawn as SVG, not emoji: me encanta, lo compraría, buena validación, gran pitch, me sorprendió, se entiende al toque. No free text, no custom reactions. |
| BR-05 | **One per person per item per reaction.** A person is one login (a team logs in as one actor; each staff member has a personal code). Repeating a reaction changes nothing; taking it back is allowed. Nobody reacts to their own team's items (extends 003/FR-09). |
| BR-06 | **Reactions are colour, not score.** They never feed the rubric, the market or the achievements (003/BR-08, 001/ADR-0004). |

## 2. Functional requirements (FR)

| ID | Requirement |
| --- | --- |
| FR-01 | `GET /gallery` returns teams that have at least one listed item, grouped by team: name, vertical, pitch line and items (published pitch, social posts), each with reaction counts and the viewer's own reactions. The API keeps returning posts; the web shows only the published pitches (owner decision, 18 Dec): social posts live in the Social tab. |
| FR-02 | Visibility is enforced in the API, not the UI. While closed, a team token gets 403 on listing, reacting and the deck download. Each refusal is written to `audit_event` (`gallery_denied`); each switch change too (`gallery_switch`). |
| FR-03 | `POST /organizer/gallery {open}` flips the switch (organizer only). `GET /gallery/status` tells the web app whether to show the entry point and does not log. |
| FR-04 | A team publishes its pitch with `POST /gallery/pitch`: a pitch line (≤ 140 chars), the current deck as a snapshot and/or an https video link. `DELETE /gallery/pitch` unpublishes. Both are append-only (`gallery_entry`). Publishing is allowed any time; it shows once the gallery opens. |
| FR-05 | Reactions are append-only events (`gallery_reaction_event`); the latest event per (item, person, reaction) is the state. Items are `post:<id>` or `pitch:<team>`. |
| FR-06 | Videos load lazily and never autoplay. The service never fetches or embeds a team's URL; the browser does. |
| FR-07 | The web page works at 375 and 1440 px and its copy is in voseo. |
| FR-08 | Entry points: a tile in the hub's side quests once the gallery is open (needs 005), and links in the jury and staff views (always). Until 005 lands, the team nav shows a "Galería" tab while it is open. |

## 3. Open questions

| ID | Question | Default |
| --- | --- | --- |
| OQ-01 | Should a pitch video be an uploaded file? | No. Teams paste a link, like social posts, so no new storage or transcoding. |
