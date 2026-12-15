-- Spec 002 FR-13, OQ-07 (spec 003 design §2.7, §9): entrevistas a perfiles. One row per answer a
-- team got: a profile (resolved filters) asked one question from the closed menu. Repeating the
-- same profile and question returns the stored row, so the cap counts distinct answers.
-- `profile_key` is the canonical JSON of the resolved filters and seeds the persona sample.
-- `launch_window` is the launch the answer counts against for the cap. Append-only. Team data: a
-- team reads and writes its own rows; staff read all.

create table interview (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  launch_window int not null check (launch_window >= 1),
  profile jsonb not null check (jsonb_typeof(profile) = 'object'),
  profile_key text not null,
  question_id text not null check (char_length(question_id) between 1 and 40),
  question_kind text not null check (question_kind in ('interest', 'behaviour', 'hypothetical')),
  wording text not null check (char_length(wording) between 1 and 300),
  result jsonb not null check (jsonb_typeof(result) = 'object'),
  created_at timestamptz not null default now()
);
create index on interview (team_id, profile_key, question_id);
create index on interview (team_id, launch_window);

create trigger interview_append_only before update or delete on interview
  for each row execute function forbid_change();
alter table interview enable row level security;
alter table interview force row level security;
create policy read_scope on interview for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on interview for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));
grant select, insert on interview to gtmlab_app;
