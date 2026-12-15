-- Spec 003 design §2.7 (FR-13, OQ-08, BR-09): encuestas al mercado. One row per survey a team
-- ran; repeating a question returns the stored row instead of adding one. `question_key` is the
-- normalized wording (engine/survey.normalize), which also seeds the sample. `launch_window` is
-- the launch the survey counts against for the cap (the next launch close not yet passed).
-- `gap`: the question needs a market attribute nobody has appended yet; staff list these
-- (GET /organizer/market/gaps) to research and append (FR-12). Append-only. Team data: a team
-- reads and writes its own rows; staff read all.

create table survey (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  launch_window int not null check (launch_window >= 1),
  question_kind text not null
    check (question_kind in ('interest', 'behaviour', 'hypothetical', 'attribute')),
  target text check (char_length(target) <= 80),
  wording text not null check (char_length(wording) between 1 and 300),
  question_key text not null,
  result jsonb not null check (jsonb_typeof(result) = 'object'),
  gap boolean not null default false,
  created_at timestamptz not null default now()
);
create index on survey (team_id, question_key);
create index on survey (team_id, launch_window) where not gap;
create index on survey (id desc) where gap;

create trigger survey_append_only before update or delete on survey
  for each row execute function forbid_change();
alter table survey enable row level security;
alter table survey force row level security;
create policy read_scope on survey for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on survey for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));
grant select, insert on survey to gtmlab_app;
