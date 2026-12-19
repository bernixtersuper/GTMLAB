-- Spec 002 FR-14 (18 Dec): the influencer pitch is read by an LLM (role `influencer_pitch`) into its
-- closed category, with keywords as the fallback. One row per distinct pitch, keyed by input hash
-- (pitch, categories, prompt version, model), so the same pitch always reads the same (NFR-03).
-- Not team data: written and read as `system`, staff can read it. Append-only.
create table pitch_classification (
  input_hash text primary key,
  input jsonb not null,
  output jsonb not null,
  method text not null check (method in ('keywords', 'llm')),
  model text,
  created_at timestamptz not null default now()
);
create trigger pitch_classification_append_only before update or delete on pitch_classification
  for each row execute function forbid_change();
alter table pitch_classification enable row level security;
alter table pitch_classification force row level security;
create policy staff_read on pitch_classification for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system'));
create policy system_write on pitch_classification for insert with check (
  current_setting('app.role', true) = 'system');
grant select, insert on pitch_classification to gtmlab_app;

alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','market_chat','influencer',
                  'case_wording','survey_options','influencer_pitch','eval'));
