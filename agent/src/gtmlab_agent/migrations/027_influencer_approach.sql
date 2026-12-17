-- Spec 002 FR-14: influencer approach. One row per reply a team got: an influencer approached with
-- one approach and an optional pitch (kept as its closed category, never read by the reply rules).
-- The reply comes from deterministic fit rules (ADR-0001); `wording` is the Spanish text shown
-- (LLM or template). Repeating the same input (`input_key`) returns the stored row, so the same
-- inputs always give the same reply (NFR-03). A `counter` the team takes becomes a new `accept`
-- row with `counter_of` pointing at it. `after_launch` is how many launches the team had done: a
-- deal is used up by the first later launch that includes the influencer.
-- Append-only. Team data: a team reads and writes its own rows; staff read all.

create table influencer_approach (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  influencer_id text not null check (char_length(influencer_id) between 1 and 60),
  approach text not null check (char_length(approach) between 1 and 40),
  pitch_category text not null check (char_length(pitch_category) between 1 and 40),
  input_key text not null,
  fit numeric(6,4) not null,
  decision text not null check (decision in ('accept', 'counter', 'decline')),
  offered_approach text not null,
  price_factor numeric(5,4),
  price_usd numeric(12,2),
  wording text not null check (char_length(wording) between 1 and 600),
  wording_by text not null check (wording_by in ('template', 'llm')),
  counter_of bigint references influencer_approach(id),
  after_launch int not null check (after_launch >= 0),
  created_at timestamptz not null default now(),
  check ((decision = 'decline') = (price_usd is null))
);
create index on influencer_approach (team_id, influencer_id, id desc);
create index on influencer_approach (team_id, input_key);

create trigger influencer_approach_append_only before update or delete on influencer_approach
  for each row execute function forbid_change();
alter table influencer_approach enable row level security;
alter table influencer_approach force row level security;
create policy read_scope on influencer_approach for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on influencer_approach for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));
grant select, insert on influencer_approach to gtmlab_app;

-- The reply wording logs its LLM calls under its own gateway role.
alter table llm_call drop constraint llm_call_role_check;
alter table llm_call add constraint llm_call_role_check
  check (role in ('coach','assessor','brief','jury_qa','classifier','market_chat','influencer','eval'));
