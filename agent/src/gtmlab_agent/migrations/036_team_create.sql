-- #171: an organizer adds a team during the event (overbooking). Insert only, same scope as the
-- update policy of 033: organizer and system. Teams, jurors and mentors still cannot write `team`.
grant insert (id, name, code_hash, code_hint) on team to gtmlab_app;
create policy organizer_insert on team for insert
  with check (current_setting('app.role', true) in ('organizer','system'));
