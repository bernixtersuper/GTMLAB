-- Spec 002 design §9.1–9.2: editable event schedule and staff messages (FR-30, FR-32).

create table schedule_version (                 -- append-only: the history is the table (FR-30)
  version int primary key check (version >= 1),
  items jsonb not null,
  created_by text not null,
  created_at timestamptz not null default now()
);

create table staff_message (                    -- append-only (BR-14)
  id uuid primary key default gen_random_uuid(),
  body text not null check (char_length(body) between 2 and 280),
  level text not null check (level in ('info','urgent')),
  targets text[],                               -- null = every team
  link text,
  sent_by text not null,
  sent_by_role text not null check (sent_by_role in ('organizer','mentor','juror')),
  created_at timestamptz not null default now()
);

create table staff_message_withdrawal (         -- append-only
  message_id uuid primary key references staff_message(id),
  withdrawn_by text not null,
  withdrawn_at timestamptz not null default now()
);

do $$
declare t text;
begin
  foreach t in array array['schedule_version','staff_message','staff_message_withdrawal'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;

-- Everyone reads the schedule; only organizers change it.
create policy any_read on schedule_version for select using (true);
create policy organizer_write on schedule_version for insert with check (
  current_setting('app.role', true) in ('organizer','system'));

-- Teams read messages for everyone or for themselves (BR-09); staff read all.
create policy read_scope on staff_message for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or (current_setting('app.role', true) = 'team'
      and (targets is null or current_setting('app.team_id', true) = any(targets))));
create policy staff_write on staff_message for insert with check (
  current_setting('app.role', true) in ('juror','mentor','organizer')
  and sent_by_role = current_setting('app.role', true));

create policy any_read on staff_message_withdrawal for select using (true);
create policy organizer_write on staff_message_withdrawal for insert with check (
  current_setting('app.role', true) in ('organizer','system'));

-- A moved launch close moves open cases due at it (design §9.1).
grant update (due_at) on case_instance to gtmlab_app;
