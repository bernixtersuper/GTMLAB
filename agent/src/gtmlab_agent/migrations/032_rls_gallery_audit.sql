-- #143: a team reads published gallery entries of other teams while the Galería is open.
-- Before, `read_scope` let a team read only its own rows, so reacting to another team's pitch
-- answered 404 (the item lookup reads gallery_entry as the team).
-- #144: audit_event had no row-level security; a team scope read every team's events,
-- including juror verdicts and comments (spec 002 FR-10 / OQ-08).

-- gallery_entry. The latest row per team says whether it is published, so a team that is not
-- the owner must see the latest row of every team, and "latest" cannot be computed inside a
-- policy on the same table (infinite recursion). Other teams therefore see 'publish' and
-- 'unpublish' rows only while `gallery_open` is true; `unpublish` rows carry no content, and
-- `current_entry` (order by id desc limit 1) still answers "not published" after a withdrawal.
-- Drafts never reach this table (a deck uploaded in Pitch is not an entry), so they stay private.
drop policy read_scope on gallery_entry;
create policy read_scope on gallery_entry for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true)
  or (current_setting('app.role', true) = 'team'
      and exists (select 1 from app_flag f where f.key = 'gallery_open' and f.value = 'true'::jsonb))
);

-- audit_event: staff and system read; a team reads nothing. Every role keeps inserting (the
-- insert path is used by teams, staff and the unscoped admin connection that flips the Galería).
alter table audit_event enable row level security;
alter table audit_event force row level security;
create policy read_scope on audit_event for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system'));
create policy insert_any on audit_event for insert with check (true);
