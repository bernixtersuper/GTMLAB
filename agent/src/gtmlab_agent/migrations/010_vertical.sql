-- Spec 004 FR-01..FR-04, BR-02, BR-09: the team's vertical. Append-only; the newest row per team
-- wins. A team inserts once for itself (the service enforces "only once"); organizers override.
create table team_vertical (
  seq bigserial primary key,
  team_id text not null references team(id),
  vertical_id text not null,             -- id from config/verticals.yaml
  chosen_by_role text not null check (chosen_by_role in ('team','organizer')),
  chosen_by text not null,               -- actor id
  reason text,
  created_at timestamptz not null default now()
);
create index on team_vertical (team_id, seq desc);
create trigger team_vertical_append_only before update or delete on team_vertical
  for each row execute function forbid_change();
alter table team_vertical enable row level security;
alter table team_vertical force row level security;
create policy read_scope on team_vertical for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy write_scope on team_vertical for insert with check (
  (current_setting('app.role', true) = 'organizer' and chosen_by_role = 'organizer')
  or (current_setting('app.role', true) = 'team' and chosen_by_role = 'team'
      and team_id = current_setting('app.team_id', true)));
grant select, insert on team_vertical to gtmlab_app;
grant usage on sequence team_vertical_seq_seq to gtmlab_app;
