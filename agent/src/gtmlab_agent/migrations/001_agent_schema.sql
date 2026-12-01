-- Agent-owned tables (spec 001 design §3). Platform and engine tables belong to roadmap A2.

-- PROVISIONAL stand-in until roadmap A2 lands the platform `team` table. Same name and key so the
-- foreign keys below keep working when A2's migration replaces it.
create table if not exists team (
  id text primary key,
  code text unique not null,
  name text not null
);

-- Non-owner role that RLS applies to (see db.scoped_tx). Roles are cluster-wide.
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'gtmlab_app') then
    create role gtmlab_app nologin;
  end if;
end $$;
do $$ begin
  execute format('grant gtmlab_app to %I', current_user);
end $$;

create table decision (                         -- append-only (BR-09, ADR-0003)
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  kind text not null check (kind in ('icp','channel','price','pivot','hypothesis_dropped','other')),
  summary text not null,
  alternatives text[] not null default '{}',
  rationale text not null,
  evidence jsonb not null default '[]',           -- [{type:'launch'|'survey'|'traction', id}]
  author text not null check (author in ('team','agent')),       -- BR-03
  source text not null check (source in ('chat','manual_form')), -- FR-19
  supersedes uuid references decision(id),
  thread_id text,
  message_id text,
  tool_call_id text,
  unique (thread_id, tool_call_id)               -- interrupt resume re-runs the node (T-01)
);
create index on decision (team_id, created_at);

create function forbid_change() returns trigger language plpgsql as $$
begin
  raise exception '% is append-only', tg_table_name;
end $$;
create trigger decision_append_only before update or delete on decision
  for each row execute function forbid_change();

create table checkpoint_def (                   -- from config/checkpoints.yaml (FR-16)
  id text not null,
  version int not null,
  title_es text not null,
  opens_at timestamptz not null,
  due_at timestamptz not null,
  deliverables jsonb not null,                  -- [{key, label_es, required, rubric_hint}]
  launch_no int,
  loaded_at timestamptz not null default now(),
  primary key (id, version)
);

create table submission (
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  checkpoint_id text not null,
  checkpoint_version int not null,
  submitted_at timestamptz not null default now(),
  late boolean not null,                        -- BR-05
  deliverables jsonb not null,
  evidence jsonb not null default '[]',
  source text not null check (source in ('chat','manual_form')),
  thread_id text,
  tool_call_id text,
  unique (thread_id, tool_call_id),
  foreign key (checkpoint_id, checkpoint_version) references checkpoint_def(id, version)
);

create table assessment (                       -- advisory, never shown to teams (OQ-04)
  id uuid primary key default gen_random_uuid(),
  submission_id uuid not null references submission(id),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  model text not null,
  prompt_version text not null,
  coverage jsonb not null,
  gaps text[] not null default '{}',
  rationale text not null,
  injection_suspected boolean not null default false
);

create table ruling (
  id uuid primary key default gen_random_uuid(),
  submission_id uuid not null references submission(id),
  team_id text not null references team(id),
  juror_id text not null,
  created_at timestamptz not null default now(),
  verdict text not null check (verdict in ('approved','needs_work','rejected')),
  comment text
);

create table team_brief (                       -- cached (NFR-08)
  team_id text not null references team(id),
  input_hash text not null,
  generated_at timestamptz not null default now(),
  body_md text not null,
  citations jsonb not null,
  primary key (team_id, input_hash)
);

create table flag (                             -- injection attempts (BR-08, FR-18)
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  at timestamptz not null default now(),
  kind text not null,
  excerpt text not null,
  reviewed_by text
);

create table audit_event (                      -- every tool call and agent write (NFR-04)
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  actor_role text not null,
  actor_id text not null,
  team_id text,
  kind text not null,
  tool text,
  input jsonb,
  output_ref text,
  trace_id text
);

create table llm_call (                         -- spend meter (NFR-07, ADR-0007)
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  role text not null check (role in ('coach','assessor','brief','jury_qa','eval')),
  team_id text,
  model text not null,
  input_tokens int not null,
  cache_read_tokens int not null default 0,
  cache_write_tokens int not null default 0,
  output_tokens int not null,
  usd numeric(10,6) not null,
  stop_reason text,
  trace_id text
);

create table app_flag (                         -- runtime switches, e.g. agent_enabled (design §4.4)
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now(),
  updated_by text
);
insert into app_flag (key, value) values ('agent_enabled', 'true');

-- Row-level security: second line of defense behind ctx filtering (design §2, BR-06, NFR-05).
-- Staff read everything; mentors never write; a team only touches its own rows.
do $$
declare t text;
begin
  foreach t in array array['decision','submission','assessment','ruling','team_brief','flag'] loop
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format($p$create policy read_scope on %I for select using (
        current_setting('app.role', true) in ('juror','mentor','organizer','system')
        or team_id = current_setting('app.team_id', true))$p$, t);
    execute format($p$create policy write_scope on %I for insert with check (
        current_setting('app.role', true) in ('juror','organizer','system')
        or (current_setting('app.role', true) = 'team'
            and team_id = current_setting('app.team_id', true)))$p$, t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;
-- The append-only trigger, not a missing grant, is what rejects UPDATE/DELETE (clear error for BR-09).
grant update, delete on decision to gtmlab_app;  -- so the trigger, not a grant error, reports BR-09
create policy upd on decision for update using (true);
create policy del on decision for delete using (true);
grant select on team, checkpoint_def, app_flag to gtmlab_app;
grant insert on audit_event, llm_call to gtmlab_app;
grant select on llm_call to gtmlab_app;
