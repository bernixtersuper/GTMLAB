-- Organizer panel (FR-18): read activity, mark injection flags as reviewed.
grant select on audit_event to gtmlab_app;
grant update (reviewed_by) on flag to gtmlab_app;
create policy review_scope on flag for update
  using (current_setting('app.role', true) = 'organizer')
  with check (current_setting('app.role', true) = 'organizer');
