-- Spec 003 design §2.6 (FR-14, BR-11): broadcast market events, the diario de la noche.
-- Append-only: a launch applies every event published at or before it ran, so a past launch never
-- changes. Withdrawing an event is a new row with `withdraws` set (engine/events.py), never a
-- delete. `case_id` is the live case (002 case_def, source 'live', targets null) published with it.
-- Staff (and the engine, as `system`) read; only organizers insert. Teams get the news as a case.

create table market_event (
  id bigint generated always as identity primary key,
  kind text not null check (kind in ('budget_shift')),
  params jsonb not null check (jsonb_typeof(params) = 'object'),
  headline_es text not null check (length(headline_es) between 3 and 200),
  body_es text not null default '' check (length(body_es) <= 3000),
  published_by text not null references staff(id),
  published_at timestamptz not null default now(),
  withdraws bigint references market_event(id),
  case_id text
);

-- an event is withdrawn at most once
create unique index market_event_withdraws_once on market_event (withdraws)
  where withdraws is not null;

create trigger market_event_append_only before update or delete on market_event
  for each row execute function forbid_change();
alter table market_event enable row level security;
alter table market_event force row level security;
create policy staff_read on market_event for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system'));
create policy organizer_write on market_event for insert with check (
  current_setting('app.role', true) = 'organizer');
grant select, insert on market_event to gtmlab_app;
