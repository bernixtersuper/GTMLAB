-- Spec 003 design §2.2 (FR-12, BR-09): attributes appended to the market by organizers when a
-- query or encuesta hits a data gap. Values are not stored: engine/attributes.has_attr derives
-- them from a stable hash of the persona id, so the persona table is never rewritten.
-- by_segment: optional {"zone": {id: p}, "age_band": {id: p}, "nse": {id: p}}; the most specific
-- match wins, zone > age_band > nse. Ids are checked against config/market.yaml by the API.
-- Staff (and the engine, as `system`) read; only organizers insert; nothing is updated or deleted.

create table market_attribute (
  id bigint generated always as identity primary key,
  key text not null unique check (key ~ '^[a-z][a-z0-9_]{1,39}$'),
  label_es text not null check (length(label_es) between 1 and 200),
  prevalence numeric not null check (prevalence between 0 and 1),
  by_segment jsonb not null default '{}' check (jsonb_typeof(by_segment) = 'object'),
  source text not null check (length(source) between 1 and 500),
  added_by text not null references staff(id),
  added_at timestamptz not null default now()
);

create trigger market_attribute_append_only before update or delete on market_attribute
  for each row execute function forbid_change();
alter table market_attribute enable row level security;
alter table market_attribute force row level security;
create policy staff_read on market_attribute for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system'));
create policy organizer_write on market_attribute for insert with check (
  current_setting('app.role', true) = 'organizer');
grant select, insert on market_attribute to gtmlab_app;
