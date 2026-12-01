-- Timeline (FR-09, FR-11, design §3): one time axis per team. security_invoker so RLS applies.
-- Launch and survey rows join here once the engine tables from roadmap A2 exist.
create view timeline with (security_invoker = true) as
  select team_id, created_at as at, 'decision' as kind, id::text as ref,
         jsonb_build_object('kind', kind, 'summary', summary, 'alternatives', alternatives,
           'rationale', rationale, 'evidence', evidence, 'author', author, 'source', source,
           'supersedes', supersedes) as detail
  from decision
  union all
  select team_id, submitted_at, 'submission', id::text,
         jsonb_build_object('checkpoint_id', checkpoint_id, 'late', late,
           'deliverables', deliverables, 'evidence', evidence, 'source', source)
  from submission
  union all
  select team_id, created_at, 'ruling', id::text,
         jsonb_build_object('submission_id', submission_id, 'verdict', verdict, 'comment', comment)
  from ruling;
grant select on timeline to gtmlab_app;
