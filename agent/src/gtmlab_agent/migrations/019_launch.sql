-- Spec 003 FR-17, design §2.8: the provisional `launch` table (006) becomes the engine's table.
-- Same primary key (team_id, launch_no) and RLS; the new columns are null on rows written before
-- the engine (the demo seed's hand-made launches).
alter table launch
  add column budget jsonb,               -- {instagram_usd, tiktok_usd, influencers, events}
  add column classification_hash text,   -- classification.input_hash the launch ran on
  add column engine_version text;        -- engine.launch.ENGINE_VERSION
