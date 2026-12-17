-- Spec 002 FR-07 (numbered after 027, which also rewrites the llm_call role check): cache of the optional LLM wording pass over a case narrative. Keyed by the hash
-- of (prompt version, model, deterministic narrative), so the same inputs always give the same
-- text and the model is never asked twice. Not team data (the text carries no team id): staff and
-- `system` read it, only `system` writes. Rows are never changed.
alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','market_chat','influencer','case_wording','eval'));

create table case_wording (
  input_hash text primary key,
  output text not null,
  model text not null,
  prompt_version text not null,
  created_at timestamptz not null default now()
);

create trigger case_wording_append_only before update or delete on case_wording
  for each row execute function forbid_change();
alter table case_wording enable row level security;
alter table case_wording force row level security;
create policy staff_read on case_wording for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system'));
create policy system_write on case_wording for insert with check (
  current_setting('app.role', true) = 'system');
grant select, insert on case_wording to gtmlab_app;
