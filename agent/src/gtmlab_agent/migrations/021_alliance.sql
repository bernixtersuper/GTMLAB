-- Spec 003 FR-16, BR-12, OQ-09, design §2.4: alliances between two teams, registered by staff.
-- Append-only. An alliance is active until it has an `alliance_dissolution` row (staff undoing a
-- registration made by mistake). "One active alliance per team" (OQ-09) is enforced by the API
-- under a transaction lock (alliances.register); a check can't see across the two tables.

create table alliance (
  id bigint generated always as identity primary key,
  team_a text not null references team(id),
  team_b text not null references team(id),
  created_by text not null references staff(id),
  created_at timestamptz not null default now(),
  check (team_a < team_b)                       -- one row per pair, never a team with itself
);
create index on alliance (team_a);
create index on alliance (team_b);

create table alliance_dissolution (
  alliance_id bigint primary key references alliance(id),  -- at most one per alliance
  reason text not null check (char_length(btrim(reason)) between 1 and 500),
  created_by text not null references staff(id),
  created_at timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['alliance','alliance_dissolution'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format('grant select, insert on %I to gtmlab_app', t);
    execute format($p$create policy organizer_write on %I for insert with check (
        current_setting('app.role', true) = 'organizer')$p$, t);
  end loop;
end $$;
-- So the trigger, not a grant error, reports append-only.
grant update, delete on alliance to gtmlab_app;
create policy upd on alliance for update using (true);
create policy del on alliance for delete using (true);

-- Staff read every alliance; a team reads only the ones it is part of (001/BR-06).
create policy read_scope on alliance for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or current_setting('app.team_id', true) in (team_a, team_b));
-- The subquery runs under alliance's own policy, so a team sees only its alliances' rows.
create policy read_scope on alliance_dissolution for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or exists (select 1 from alliance a where a.id = alliance_id));
