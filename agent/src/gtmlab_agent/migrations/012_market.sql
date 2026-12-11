-- Spec 003 design §2.1 (FR-17, NFR-02, A-03): the synthetic market. Loaded once at boot by
-- engine_store.ensure_market; personas are immutable.
-- Personas are not team data: staff (and the engine, as `system`) read them; teams only see
-- what the engine computes for them (traction, surveys). Only `system` inserts.

create table persona (
  id text primary key,
  zone text not null,
  age int not null check (age between 0 and 120),
  nse text not null,
  budget_usd numeric(10,2) not null check (budget_usd >= 0),
  adopter text not null,
  interests text[] not null default '{}',
  channels text[] not null default '{}'
);

create table market_version (                   -- one row per load
  id bigint generated always as identity primary key,
  seed bigint not null,
  config_hash text not null,
  n int not null check (n > 0),
  dataset_hash text not null,
  loaded_at timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['persona','market_version'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format($p$create policy staff_read on %I for select using (
        current_setting('app.role', true) in ('juror','mentor','organizer','system'))$p$, t);
    execute format($p$create policy system_write on %I for insert with check (
        current_setting('app.role', true) = 'system')$p$, t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;
