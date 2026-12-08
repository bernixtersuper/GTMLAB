-- Spec 004 FR-05..FR-09, BR-05: staff awards and revocations of achievements. Append-only; the
-- newest row per (team, achievement) wins. Automatic unlocks are computed on read, never stored.
create table achievement_award (
  seq bigserial primary key,
  team_id text not null references team(id),
  achievement_id text not null,
  action text not null check (action in ('award','revoke')),
  by_actor text not null,
  note text,
  created_at timestamptz not null default now()
);
create index on achievement_award (team_id, achievement_id, seq desc);
create trigger achievement_award_append_only before update or delete on achievement_award
  for each row execute function forbid_change();
alter table achievement_award enable row level security;
alter table achievement_award force row level security;
create policy read_scope on achievement_award for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy write_scope on achievement_award for insert with check (
  current_setting('app.role', true) = 'organizer');
grant select, insert on achievement_award to gtmlab_app;
grant usage on sequence achievement_award_seq_seq to gtmlab_app;
