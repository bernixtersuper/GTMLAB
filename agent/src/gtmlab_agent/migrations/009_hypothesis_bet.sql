-- Spec 002 rev 3 (FR-22, design §9.5b): the team's "main bet" can move between hypotheses.
-- Append-only; the latest row is the current bet. hypothesis_id null = no main bet.
create table hypothesis_bet (
  seq bigserial primary key,
  team_id text not null references team(id),
  hypothesis_id uuid references hypothesis(id),
  created_at timestamptz not null default now()
);
create trigger hypothesis_bet_append_only before update or delete on hypothesis_bet
  for each row execute function forbid_change();
alter table hypothesis_bet enable row level security;
alter table hypothesis_bet force row level security;
create policy read_scope on hypothesis_bet for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy write_scope on hypothesis_bet for insert with check (
  current_setting('app.role', true) = 'team' and team_id = current_setting('app.team_id', true));
grant select, insert on hypothesis_bet to gtmlab_app;
grant usage on sequence hypothesis_bet_seq_seq to gtmlab_app;
