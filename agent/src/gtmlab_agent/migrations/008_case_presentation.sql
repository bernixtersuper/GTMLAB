-- Spec 002 design §9.4 (FR-33): a case arrives as an incident from a sender, with an exhibit
-- drawn from the team's own data. Presentation only; triggers and resolutions don't change.
alter table case_def add column sender jsonb;   -- {name_es, role_es}
alter table case_def add column exhibit text not null default 'none'
  check (exhibit in ('zone_conversion','channel_cac','unit_margin','cash_runway','none'));
