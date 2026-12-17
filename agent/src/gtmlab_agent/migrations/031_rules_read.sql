-- Spec 005 FR-02 (rev), FR-07: the team marked "Cómo se juega" as read, which opens Lab.
-- One row per team (idempotent, first read wins). Append-only: progress elsewhere stays derived.
create table rules_read (
  team_id text primary key references team(id),
  read_by text,
  read_at timestamptz not null default now()
);

create trigger rules_read_append_only before update or delete on rules_read
  for each row execute function forbid_change();
alter table rules_read enable row level security;
alter table rules_read force row level security;
create policy read_scope on rules_read for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on rules_read for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));
grant select, insert on rules_read to gtmlab_app;
