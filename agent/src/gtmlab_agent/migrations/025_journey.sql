-- Spec 005 FR-05, design §2: staff unlock a step of the guided path (or all, '*') for a team.
-- Append-only. Progress itself is never stored: it is derived from the team's saved data.
create table journey_unlock (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  step text not null check (step in
    ('*','rules','lab','validate','launch','cases','cash','pitch')),
  reason text not null check (char_length(btrim(reason)) between 1 and 500),
  created_by text not null references staff(id),
  created_at timestamptz not null default now()
);
create index on journey_unlock (team_id, created_at);

create trigger journey_unlock_append_only before update or delete on journey_unlock
  for each row execute function forbid_change();
alter table journey_unlock enable row level security;
alter table journey_unlock force row level security;
create policy read_scope on journey_unlock for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy organizer_write on journey_unlock for insert with check (
  current_setting('app.role', true) = 'organizer');
grant select, insert on journey_unlock to gtmlab_app;
grant usage on sequence journey_unlock_id_seq to gtmlab_app;
