-- Juror, mentor and organizer credentials (FR-10, OQ-03). One shared code per person, like teams.
-- PROVISIONAL until the platform (roadmap E1) decides how staff log in.
create table staff (
  id text primary key,
  role text not null check (role in ('juror','mentor','organizer')),
  code text unique not null,
  name text not null
);
