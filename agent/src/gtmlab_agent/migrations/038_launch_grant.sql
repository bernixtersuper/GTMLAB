-- 18 Dec, during the event: an organizer gives a team extra launch chances (a team that lost one
-- to a bug, such as a wrong vertical). One row per grant, with who and why. The team may launch
-- while it has done fewer than `window_no + granted` launches, up to `3 + granted` in total, and
-- never after the last close. Append-only: a mistaken grant is not undone, it's noted.
-- Team data: a team reads its own grants; staff read all; only an organizer writes.
create table launch_grant (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  extra int not null check (extra between 1 and 3),
  reason text not null check (char_length(reason) between 3 and 500),
  granted_by text not null check (char_length(granted_by) between 1 and 120),
  created_at timestamptz not null default now()
);
create index on launch_grant (team_id);

create trigger launch_grant_append_only before update or delete on launch_grant
  for each row execute function forbid_change();
alter table launch_grant enable row level security;
alter table launch_grant force row level security;
create policy read_scope on launch_grant for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system')
  or team_id = current_setting('app.team_id', true));
create policy organizer_write on launch_grant for insert with check (
  current_setting('app.role', true) = 'organizer');
grant select, insert on launch_grant to gtmlab_app;

-- A granted launch is number 4 or later. The window a launch ran in is still 1 to 3.
alter table launch drop constraint launch_launch_no_check;
alter table launch add constraint launch_launch_no_check check (launch_no between 1 and 12);
