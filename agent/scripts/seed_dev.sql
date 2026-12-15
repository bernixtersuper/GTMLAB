-- Local dev seed: 10 teams (spec 004 FR-14, 003/BR-01) and staff codes.
insert into team (id, code, name) values
  ('team-1','EQ1A2B','Equipo 1'), ('team-2','EQ2C3D','Equipo 2'), ('team-3','EQ3E4F','Equipo 3'),
  ('team-4','EQ4G5H','Equipo 4'), ('team-5','EQ5J6K','Equipo 5'), ('team-6','EQ6L7M','Equipo 6'),
  ('team-7','EQ7N8P','Equipo 7'), ('team-8','EQ8Q9R','Equipo 8'), ('team-9','EQ9S2T','Equipo 9'),
  ('team-10','EQ0U3V','Equipo 10')
on conflict do nothing;
insert into staff (id, role, code, name) values
  ('juror-1','juror','JUR001','Jurado 1'), ('juror-2','juror','JUR002','Jurado 2'),
  ('mentor-1','mentor','MEN001','Mentor 1'), ('org-1','organizer','ORG001','Organización')
on conflict do nothing;
