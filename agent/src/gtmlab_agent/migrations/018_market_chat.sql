-- Spec 003 FR-11 (T-25): the staff market chat logs its LLM calls under its own gateway role, so
-- its spend shows apart from the jury Q&A in the meter (NFR-07, ADR-0007).
-- Keeps 'classifier' from 017_llm_call_classifier.sql.
alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','market_chat','eval'));
