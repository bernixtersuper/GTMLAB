-- Spec 003 design §3 (FR-18): the canvas classifier calls the LLM through the gateway as its own
-- role, so its spend shows up in the meter like every other call.
alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','eval'));
