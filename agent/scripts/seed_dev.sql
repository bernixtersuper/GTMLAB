-- Local dev seed: 6 teams and staff codes (provisional tables, see 001/002 migrations).
insert into team (id, code, name) values
  ('team-1','EQ1A2B','Equipo 1'), ('team-2','EQ2C3D','Equipo 2'), ('team-3','EQ3E4F','Equipo 3'),
  ('team-4','EQ4G5H','Equipo 4'), ('team-5','EQ5J6K','Equipo 5'), ('team-6','EQ6L7M','Equipo 6')
on conflict do nothing;
insert into staff (id, role, code, name) values
  ('juror-1','juror','JUR001','Jurado 1'), ('mentor-1','mentor','MEN001','Mentor 1'),
  ('org-1','organizer','ORG001','Organización')
on conflict do nothing;
