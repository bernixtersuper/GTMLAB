-- Spec 003 design §3 (FR-18, BR-07, NFR-02): canvas classification cache. Keyed by the hash of
-- the canvas fields that matter, so the same canvas always gets the same classification and the
-- LLM is never asked twice. Shared across teams (two identical canvases share a row), so it is not
-- team data: staff and `system` read it, only `system` writes. Rows are never changed.

create table classification (
  input_hash text primary key,
  input jsonb not null,
  output jsonb not null,
  method text not null check (method in ('keywords', 'llm')),
  model text,
  created_at timestamptz not null default now()
);

create trigger classification_append_only before update or delete on classification
  for each row execute function forbid_change();
alter table classification enable row level security;
alter table classification force row level security;
create policy staff_read on classification for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system'));
create policy system_write on classification for insert with check (
  current_setting('app.role', true) = 'system');
grant select, insert on classification to gtmlab_app;

-- A classifier flag (B2B or injection) is raised once per team and canvas, not on every read.
-- Null for flags from other sources (assessor), which stay unconstrained.
alter table flag add column input_hash text;
create unique index flag_team_input_hash on flag (team_id, input_hash) where input_hash is not null;
