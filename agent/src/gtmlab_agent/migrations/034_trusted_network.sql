-- #157: networks the organizer marks as the event venue (one public IP shared by almost everyone).
-- Login limits are looser there (see login_limit.py). Organizer and system only.
create table trusted_network (
  id bigint generated always as identity primary key,
  cidr text not null unique,
  label text,
  created_by text references staff(id),
  created_at timestamptz not null default now()
);
alter table trusted_network enable row level security;
create policy organizer_scope on trusted_network for all
  using (current_setting('app.role', true) in ('organizer','system'))
  with check (current_setting('app.role', true) in ('organizer','system'));
grant select, insert, delete on trusted_network to gtmlab_app;
grant update (label) on trusted_network to gtmlab_app;
