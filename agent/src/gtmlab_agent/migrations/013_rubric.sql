-- Spec 003 design §5: jury rubric scores and tie-breaks (FR-02, FR-04, FR-05).

create table rubric_score (                     -- append-only: latest per (juror, team, criterion)
  id bigint generated always as identity primary key,
  juror_id text not null references staff(id),
  team_id text not null references team(id),
  criterion text not null,                      -- ids from config/rubric.yaml
  score smallint not null check (score between 1 and 5),
  note text,
  created_at timestamptz not null default now()
);
create index on rubric_score (team_id, juror_id, criterion, id);

create table rubric_tiebreak (                  -- append-only (FR-05); endpoint lands in T-13
  id bigint generated always as identity primary key,
  teams text[] not null check (cardinality(teams) >= 2),
  winner text not null references team(id),
  reason text not null,
  created_by text not null references staff(id),
  created_at timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['rubric_score','rubric_tiebreak'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    -- Staff read; teams never see scores.
    execute format($p$create policy read_scope on %I for select using (
        current_setting('app.role', true) in ('juror','mentor','organizer','system'))$p$, t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;
create policy write_scope on rubric_score for insert with check (
  current_setting('app.role', true) = 'juror');
create policy write_scope on rubric_tiebreak for insert with check (
  current_setting('app.role', true) = 'organizer');

-- Organizers close and reopen scoring (FR-02).
insert into app_flag (key, value) values ('scoring_closed', 'false') on conflict do nothing;
