-- #162: the 95% spend warning is a staff message for organizers only. It carries the sentinel
-- target '__organizers__', which no team id matches, so teams never read it; mentors and jurors
-- must not either. `app_flag` is key-value, so the runtime cap (`spend_cap_usd`) needs no table.
drop policy read_scope on staff_message;
create policy read_scope on staff_message for select using (
  current_setting('app.role', true) in ('organizer','system')
  or (current_setting('app.role', true) in ('juror','mentor')
      and targets is distinct from array['__organizers__'])
  or (current_setting('app.role', true) = 'team'
      and (targets is null or current_setting('app.team_id', true) = any(targets))));
