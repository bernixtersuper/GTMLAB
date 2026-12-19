-- 18 Dec, during the event. Decks were written to the task's local disk, which every deploy
-- replaces, so an uploaded deck vanished at the next deploy while the database still pointed at
-- it. From here an upload's bytes live in Postgres, keyed by the same relative path
-- (`<team>/deck-<id>.pdf`) that workspace_version and gallery_entry already store.
-- Team data: a team reads and writes its own files; staff and system read all. Append-only: a new
-- upload is a new path.
create table upload_blob (
  path text primary key check (path ~ '^[A-Za-z0-9_-]+/deck-[A-Za-z0-9]+\.pdf$'),
  team_id text not null references team(id),
  content_type text not null check (content_type = 'application/pdf'),
  data bytea not null check (octet_length(data) between 1 and 20971520),
  created_at timestamptz not null default now()
);
create index on upload_blob (team_id);
create trigger upload_blob_append_only before update or delete on upload_blob
  for each row execute function forbid_change();
alter table upload_blob enable row level security;
alter table upload_blob force row level security;
create policy read_scope on upload_blob for select using (
  current_setting('app.role', true) in ('juror', 'mentor', 'organizer', 'system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on upload_blob for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));
grant select, insert on upload_blob to gtmlab_app;

-- Organizers adjust a team's cash (add, remove, or set the balance) as one more ledger line with
-- a reason. The ledger stays append-only: setting the balance writes the difference.
alter table cash_entry drop constraint cash_entry_category_check;
alter table cash_entry add constraint cash_entry_category_check check (category in
  ('initial','launch','influencer','interviews','expansion','revenue','other','adjustment'));

-- Teams whose deck was lost before this fix get one message asking them to upload it again (and
-- publish again in the gallery if they had). Every deck stored so far lived on the old disk.
select set_config('app.role', 'organizer', true);
insert into staff_message (body, level, targets, link, sent_by, sent_by_role)
select
  'Perdimos el deck que subiste por un problema nuestro, ya resuelto. Volvé a subirlo en'
    || ' Demo y, si lo habías publicado en la galería, publicalo de nuevo. Perdón.',
  'urgent',
  array_agg(distinct t.team_id),
  '/equipo/demo',
  'sistema',
  'organizer'
from (
  select team_id from workspace_version where deck_path is not null
  union
  select team_id from gallery_entry where deck_path is not null
) t
having count(*) > 0;
