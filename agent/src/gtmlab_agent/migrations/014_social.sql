-- Spec 003 design §6: social tab posts, withdrawals and reactions (FR-06, FR-08, FR-09).
--
-- BR-10 EXCEPTION TO TEAM ISOLATION (001/BR-06), ON PURPOSE: every authenticated role, teams
-- included, reads every team's rows in these three tables. Nothing else is opened: the policies
-- below cover only post, post_withdrawal and reaction_event, and every other team table keeps its
-- `team_id = app.team_id` read policy. Writes stay team-only and own-team-only.

create table post (                             -- append-only (FR-08)
  id uuid primary key default gen_random_uuid(),
  team_id text not null references team(id),
  kind text not null check (kind ~ '^[a-z]+$'),  -- allowed kinds come from config/social.yaml
  url text not null check (url like 'https://%' and char_length(url) <= 500),  -- never fetched
  caption text not null default '' check (char_length(caption) <= 280),
  created_at timestamptz not null default now()
);
create index on post (created_at desc);
create index on post (team_id, created_at desc);

create table post_withdrawal (                  -- append-only: a withdrawn post stays in `post`
  post_id uuid primary key references post(id),
  withdrawn_by text not null,
  created_at timestamptz not null default now()
);

-- Append-only; the effective state is the latest event (highest id) per (post, team, sticker).
create table reaction_event (
  id bigint generated always as identity primary key,
  post_id uuid not null references post(id),
  team_id text not null references team(id),
  sticker text not null,                        -- ids come from config/social.yaml
  action text not null check (action in ('add','remove')),
  created_at timestamptz not null default now()
);
create index on reaction_event (post_id, team_id, sticker, id desc);

do $$
declare t text;
begin
  foreach t in array array['post','post_withdrawal','reaction_event'] loop
    execute format('create trigger %I before update or delete on %I
                    for each row execute function forbid_change()', t || '_append_only', t);
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    -- BR-10: public to every authenticated role (see the header comment).
    execute format($p$create policy public_read on %I for select using (
        current_setting('app.role', true) in ('team','juror','mentor','organizer','system'))$p$, t);
    execute format('grant select, insert on %I to gtmlab_app', t);
  end loop;
end $$;
-- So the trigger, not a grant error, reports append-only.
grant update, delete on post to gtmlab_app;
create policy upd on post for update using (true);
create policy del on post for delete using (true);

-- Only the owning team posts and withdraws; staff never write here.
create policy team_write on post for insert with check (
  current_setting('app.role', true) = 'team' and team_id = current_setting('app.team_id', true));
create policy team_write on post_withdrawal for insert with check (
  current_setting('app.role', true) = 'team'
  and exists (select 1 from post p
              where p.id = post_id and p.team_id = current_setting('app.team_id', true)));
-- A team reacts as itself, never on its own post (FR-09).
create policy team_write on reaction_event for insert with check (
  current_setting('app.role', true) = 'team'
  and team_id = current_setting('app.team_id', true)
  and not exists (select 1 from post p where p.id = post_id and p.team_id = reaction_event.team_id));
