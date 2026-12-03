-- Spec 002 design §2: cases, form versions, cash ledger, hypotheses, retros, workspace.

-- Decision kinds and evidence types grow for cases (design §2).
alter table decision drop constraint decision_kind_check;
alter table decision add constraint decision_kind_check check (kind in
  ('icp','channel','price','pivot','hypothesis_dropped','other','case','expansion','hypothesis','product'));

create table form_version (                    -- append-only (BR-04)
  team_id text not null references team(id),
  version int not null,
  created_at timestamptz not null default now(),
  fields jsonb not null,
  case_instance_id uuid,
  decision_id uuid references decision(id),
  created_by text not null,
  primary key (team_id, version)
);

-- PROVISIONAL stand-in for the engine's launch/traction tables (roadmap A2, design §1).
create table launch (
  team_id text not null references team(id),
  launch_no int not null check (launch_no between 1 and 3),
  form_version int not null,
  budget_usd numeric(12,2) not null,
  ran_at timestamptz not null default now(),
  traction jsonb not null,
  primary key (team_id, launch_no)
);

create table case_def (
  id text not null,
  version int not null,
  source text not null check (source in ('library','live')),
  title_es text not null,
  category text not null,
  required boolean not null,
  due jsonb not null,                           -- "next_launch_close" | {hours} | {at}
  trigger jsonb not null,
  narrative_es text not null,
  questions jsonb not null default '[]',
  form_fields text[] not null default '{}',
  rubric_hints text[] not null default '{}',
  options_hint text[] not null default '{}',
  targets text[],                               -- live cases: null = every team
  published_by text,
  ord int not null default 0,
  loaded_at timestamptz not null default now(),
  primary key (id, version)
);

create table case_instance (
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  case_id text not null,
  case_version int not null,
  fired_at timestamptz not null default now(),
  due_at timestamptz,
  wave int,
  trigger_values jsonb not null default '{}',
  shown_at timestamptz,                         -- null = queued (FR-04)
  unique (team_id, case_id),                    -- re-evaluation fires nothing new (BR-02)
  foreign key (case_id, case_version) references case_def(id, version)
);

create table case_resolution (                 -- append-only; newest per instance wins
  id uuid primary key default gen_random_uuid(),
  instance_id uuid not null references case_instance(id),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  answers jsonb not null default '{}',
  diagnosis text not null,
  evidence jsonb not null default '[]',
  options jsonb not null,
  chosen text not null,
  rationale text not null,
  form_changes jsonb not null default '{}',
  late boolean not null,
  form_version int,
  decision_id uuid references decision(id),
  source text not null check (source in ('chat','manual_form'))
);

create table case_ruling (
  id uuid primary key default gen_random_uuid(),
  resolution_id uuid not null references case_resolution(id),
  team_id text not null references team(id),
  juror_id text not null,
  created_at timestamptz not null default now(),
  verdict text not null check (verdict in ('approved','needs_work','rejected')),
  comment text
);

create table cash_entry (                      -- append-only ledger (BR-11)
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  at timestamptz not null default now(),
  amount_usd numeric(12,2) not null,
  category text not null check (category in
    ('initial','launch','influencer','interviews','expansion','revenue','other')),
  reason text not null,
  ref text
);
create index on cash_entry (team_id, at);

create table hypothesis (
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  statement text not null,
  riskiest boolean not null default false
);

create table hypothesis_status (                -- append-only; newest wins
  id uuid primary key default gen_random_uuid(),
  hypothesis_id uuid not null references hypothesis(id),
  team_id text not null references team(id),
  created_at timestamptz not null default now(),
  status text not null check (status in ('open','validated','invalidated')),
  note text,
  evidence jsonb not null default '[]',
  decision_id uuid references decision(id)
);

create table retro (                            -- append-only; newest per launch wins
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  launch_no int not null,
  created_at timestamptz not null default now(),
  expected text not null,
  happened text not null,
  change text not null
);

create table workspace_version (                -- append-only (FR-18)
  team_id text not null references team(id),
  version int not null,
  created_at timestamptz not null default now(),
  fields jsonb not null,
  deck_path text,
  primary key (team_id, version)
);

do $$
declare t text;
begin
  foreach t in array array['form_version','case_resolution','cash_entry','hypothesis',
                           'hypothesis_status','retro','workspace_version'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
  end loop;
  foreach t in array array['form_version','launch','case_instance','case_resolution','case_ruling',
                           'cash_entry','hypothesis','hypothesis_status','retro','workspace_version'] loop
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
-- queued cases get shown later (FR-04): the only update allowed on case_instance
grant update (shown_at) on case_instance to gtmlab_app;
create policy show_scope on case_instance for update
  using (current_setting('app.role', true) in ('organizer','system')
         or team_id = current_setting('app.team_id', true));
grant select, insert on case_def to gtmlab_app;
-- Library cases come from config; teams never insert case definitions.
create policy any_read on case_def for select using (true);
alter table case_def enable row level security;
create policy staff_write on case_def for insert with check (
  current_setting('app.role', true) in ('juror','organizer','system'));

-- Timeline gains case, form, launch, retro events (design §2).
create or replace view timeline with (security_invoker = true) as
  select team_id, created_at as at, 'decision' as kind, id::text as ref,
         jsonb_build_object('kind', kind, 'summary', summary, 'alternatives', alternatives,
           'rationale', rationale, 'evidence', evidence, 'author', author, 'source', source,
           'supersedes', supersedes) as detail
  from decision
  union all
  select team_id, submitted_at, 'submission', id::text,
         jsonb_build_object('checkpoint_id', checkpoint_id, 'late', late,
           'deliverables', deliverables, 'evidence', evidence, 'source', source)
  from submission
  union all
  select team_id, created_at, 'ruling', id::text,
         jsonb_build_object('submission_id', submission_id, 'verdict', verdict, 'comment', comment)
  from ruling
  union all
  select team_id, coalesce(shown_at, fired_at), 'case_fired', id::text,
         jsonb_build_object('case_id', case_id, 'trigger_values', trigger_values, 'due_at', due_at)
  from case_instance where shown_at is not null
  union all
  select team_id, created_at, 'case_resolved', id::text,
         jsonb_build_object('instance_id', instance_id, 'chosen', chosen, 'late', late,
           'form_version', form_version)
  from case_resolution
  union all
  select team_id, created_at, 'form_version', version::text,
         jsonb_build_object('case_instance_id', case_instance_id, 'decision_id', decision_id)
  from form_version
  union all
  select team_id, ran_at, 'launch', launch_no::text,
         jsonb_build_object('budget_usd', budget_usd, 'form_version', form_version,
           'buyers', traction->'buyers', 'cac', traction->'cac')
  from launch
  union all
  select team_id, created_at, 'retro', id::text,
         jsonb_build_object('launch_no', launch_no, 'change', change)
  from retro;
grant select on timeline to gtmlab_app;
