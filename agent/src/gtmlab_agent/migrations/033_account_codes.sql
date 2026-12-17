-- #157: organizer-managed accounts (teams, jurors, mentors) and hardened access codes.
-- Codes are stored as HMAC-SHA256 hashes (`code_hash`, peppered with a server secret). The plain
-- `code` column stays only as a seed input: rows inserted with a plain code (seed_dev.sql, seed.sh,
-- tests) are hashed by `codes.hash_plain_codes` at boot and on login, and `code` is set to null.
-- `session_version` is copied into the JWT; rotating or disabling an account bumps it, which
-- revokes every session of that account.

alter table team  alter column code drop not null;
alter table staff alter column code drop not null;

alter table team
  add column code_hash text unique,
  add column code_hint text,                       -- last two characters, for the organizer list
  add column session_version int not null default 0,
  add column created_at timestamptz not null default now(),
  add column disabled_at timestamptz,
  add column last_login_at timestamptz;
alter table staff
  add column code_hash text unique,
  add column code_hint text,
  add column session_version int not null default 0,
  add column created_at timestamptz not null default now(),
  add column created_by text references staff(id),
  add column disabled_at timestamptz,
  add column last_login_at timestamptz;

-- The app role never reads a code or its hash (login runs on the unscoped admin connection).
revoke select on team from gtmlab_app;
grant select (id, name, session_version, created_at, disabled_at, last_login_at) on team to gtmlab_app;
grant update (name, code_hash, code_hint, session_version, disabled_at) on team to gtmlab_app;
grant select (id, role, name, session_version, created_at, created_by, disabled_at,
              last_login_at) on staff to gtmlab_app;
grant insert on staff to gtmlab_app;
grant update (code_hash, code_hint, session_version, disabled_at) on staff to gtmlab_app;

-- The last two characters of a code are not for other teams: `code_hint` is not selectable by the
-- app role. Organizer and system read it through this view (it runs with the owner's rights and
-- filters on the scope itself).
create view account_hint as
  select 'team'::text as kind, id, code_hint from team
    where current_setting('app.role', true) in ('organizer','system')
  union all
  select 'staff', id, code_hint from staff
    where current_setting('app.role', true) in ('organizer','system');
grant select on account_hint to gtmlab_app;

-- Every token issued before this migration stops working (the short seed codes die with them).
update team set session_version = session_version + 1;
update staff set session_version = session_version + 1;

-- Teams keep reading team rows as before; only the organizer (and system) writes them.
alter table team enable row level security;
create policy read_scope on team for select using (true);
create policy organizer_update on team for update
  using (current_setting('app.role', true) in ('organizer','system'))
  with check (current_setting('app.role', true) in ('organizer','system'));

-- Staff rows are readable and writable by the organizer (and system) only: jurors, mentors and
-- teams cannot list accounts. Not forced, so the owner connection (login, seeds) still works.
alter table staff enable row level security;
create policy organizer_read on staff for select using (
  current_setting('app.role', true) in ('organizer','system'));
create policy organizer_insert on staff for insert with check (
  current_setting('app.role', true) in ('organizer','system') and role in ('juror','mentor'));
create policy organizer_update on staff for update
  using (current_setting('app.role', true) in ('organizer','system') and role in ('juror','mentor'))
  with check (current_setting('app.role', true) in ('organizer','system')
              and role in ('juror','mentor'));
