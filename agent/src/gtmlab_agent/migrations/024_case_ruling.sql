-- Spec 002 FR-10: juror rulings on case resolutions are append-only, like 001 rulings (BR-04).
-- The table came with 006 without the trigger; nothing wrote to it until now.
create trigger case_ruling_append_only before update or delete on case_ruling
  for each row execute function forbid_change();
create index case_ruling_resolution on case_ruling (resolution_id, created_at);
