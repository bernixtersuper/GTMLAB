-- Spec 006 (Galería): a place where everyone sees what teams published, and reacts to it.
--
-- `gallery_entry` is a team's explicit publication of its pitch (deck snapshot and/or video link),
-- append-only: the latest row per team says whether it is published. A deck that was only
-- uploaded in Pitch (a draft) never appears; the team has to publish it. Posts from the social
-- tab are already public (003/BR-10) and are listed without an entry.
-- `gallery_reaction_event` is append-only like `reaction_event`: the latest event per
-- (item_key, actor_id, reaction) is the current state. Items are `post:<uuid>` or `pitch:<team_id>`.
-- Visibility is `app_flag.gallery_open` (default closed). The API enforces it; RLS lets a team
-- read only its own entries, so the public listing is built server-side after the check.

insert into app_flag (key, value) values ('gallery_open', 'false') on conflict do nothing;

create table gallery_entry (
  id bigint generated always as identity primary key,
  team_id text not null references team(id),
  action text not null check (action in ('publish','unpublish')),
  pitch_line text not null default '' check (char_length(pitch_line) <= 140),
  deck_path text,                                  -- snapshot of the deck at publication
  video_url text check (video_url like 'https://%' and char_length(video_url) <= 500),
  created_by text not null,
  created_at timestamptz not null default now(),
  check (action = 'unpublish' or deck_path is not null or video_url is not null)
);
create index on gallery_entry (team_id, id desc);

create table gallery_reaction_event (
  id bigint generated always as identity primary key,
  item_key text not null check (item_key ~ '^(post|pitch):[A-Za-z0-9-]{1,60}$'),
  actor_id text not null,
  actor_role text not null check (actor_role in ('team','juror','mentor','organizer')),
  team_id text references team(id),               -- the reacting team, null for staff
  reaction text not null check (reaction ~ '^[a-z0-9-]{2,40}$'),
  action text not null check (action in ('add','remove')),
  created_at timestamptz not null default now()
);
create index on gallery_reaction_event (item_key, actor_id, reaction, id desc);

do $$
declare t text;
begin
  foreach t in array array['gallery_entry','gallery_reaction_event'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;

create policy read_scope on gallery_entry for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy team_write on gallery_entry for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true));

create policy read_scope on gallery_reaction_event for select using (
  current_setting('app.role', true) in ('juror','mentor','organizer','system')
  or team_id = current_setting('app.team_id', true));
create policy write_scope on gallery_reaction_event for insert with check (
  (current_setting('app.role', true) = 'team'
   and team_id = current_setting('app.team_id', true) and actor_role = 'team')
  or (current_setting('app.role', true) in ('juror','mentor','organizer')
      and team_id is null and actor_role = current_setting('app.role', true)));
