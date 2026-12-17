-- Spec 002 FR-09: advisory assessment of a case resolution, same rules as 001 FR-07.
-- Stored apart from the resolution. Only jurors, mentors and organizers can read it: unlike
-- `assessment`, there is no team_id policy, so a team token reads zero rows (ADR-0004, OQ-04).
create table case_assessment (
  id uuid primary key default gen_random_uuid(),
  resolution_id uuid not null references case_resolution(id),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  model text not null,
  prompt_version text not null,
  strengths text[] not null default '{}',
  gaps text[] not null default '{}',
  rationale text not null,
  injection_suspected boolean not null default false
);
create index case_assessment_resolution on case_assessment (resolution_id, created_at);
create trigger case_assessment_append_only before update or delete on case_assessment
  for each row execute function forbid_change();
alter table case_assessment enable row level security;
alter table case_assessment force row level security;
create policy read_scope on case_assessment for select
  using (current_setting('app.role', true) in ('juror','mentor','organizer','system'));
create policy write_scope on case_assessment for insert
  with check (current_setting('app.role', true) = 'system');
grant select, insert on case_assessment to gtmlab_app;
