-- Spec 003 design §2.7 (FR-13, NFR-02, #78): encuestas with team-written options. A poll is a row
-- of `survey` with kind 'poll': `options` holds the options the team wrote with the closed
-- category each got, `result` the version-2 result (percentages per option, archetype, zone, age
-- band and NSE). Rows from before this migration keep their kind and result shape: the API marks
-- them `legacy`. Append-only still holds.

alter table survey drop constraint survey_question_kind_check;
alter table survey add constraint survey_question_kind_check
  check (question_kind in ('interest', 'behaviour', 'hypothetical', 'attribute', 'poll'));
alter table survey add column answer_mode text check (answer_mode in ('single', 'multiple'));
alter table survey add column options jsonb check (jsonb_typeof(options) = 'array');
alter table survey add column vertical text;
alter table survey add constraint survey_poll_shape check (
  (question_kind = 'poll') = (answer_mode is not null and options is not null));

-- Option classification cache: same options in the same vertical always get the same categories,
-- and the LLM is never asked twice (NFR-02). Shared across teams, so it is not team data: staff
-- and `system` read it, only `system` writes. Rows are never changed. Keyword fallbacks are
-- cached too, like `classification` (015).
create table option_classification (
  input_hash text primary key,
  input jsonb not null,
  output jsonb not null,
  method text not null check (method in ('keywords', 'llm')),
  model text,
  created_at timestamptz not null default now()
);
create trigger option_classification_append_only before update or delete on option_classification
  for each row execute function forbid_change();
alter table option_classification enable row level security;
alter table option_classification force row level security;
create policy staff_read on option_classification for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system'));
create policy system_write on option_classification for insert with check (
  current_setting('app.role', true) = 'system');
grant select, insert on option_classification to gtmlab_app;

-- The option classifier logs its LLM calls under its own gateway role. `case_wording` is the role
-- PR #113 (migration 026) adds; listing it here keeps this constraint valid whichever merges first.
alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','market_chat','influencer',
                  'case_wording','survey_options','eval'));
