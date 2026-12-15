-- Issue #62: one launch per window. The window a launch ran in is stored on the row, so staff
-- moving cierre-l1/2/3 afterwards doesn't change which window a past launch counts for. Null on
-- rows written before this (demo seeds, hand-made launches): the service falls back to the window
-- of `ran_at`.
alter table launch
  add column window_no int check (window_no between 1 and 3);
