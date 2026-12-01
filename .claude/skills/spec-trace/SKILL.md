---
name: spec-trace
description: Check traceability for a GTM Lab spec, so every requirement is covered by design, plan, tickets and tests, and nothing cites a requirement that doesn't exist. Use before approving a spec stage, before the feature freeze, or when asked "what's not covered".
---

# Spec trace

Input: a spec folder, `docs/specs/NNN-name/` (ask if ambiguous).

## Steps

1. Collect defined IDs from `requirements.md`: every `BR-`, `FR-`, `NFR-`, `C-`, `A-`, `OQ-` in a table's first column. Note the priority (M/S/C/W) and struck-through (dropped) ones.
2. Collect references:
   - `design.md`: IDs cited per section
   - `plan.md`: `Satisfies` column per task
   - GitHub issues with label `spec:NNN`: the `Satisfies:` line (`gh issue list --label spec:NNN --state all --json number,title,body,state`). Skip this if there are no tickets yet.
   - Tests: `grep -rnoE 'test_(fr|nfr|br)[0-9]+' --include='*.py' --include='*.ts*'` (normalize to `FR-04` etc.)
3. Report one table (requirement × design / plan / ticket / test), then these lists:
   - **Gaps:** an M or S requirement missing from a stage that should already exist. Only check stages that exist: no plan.md yet means plan coverage isn't a gap.
   - **Dangling:** references to IDs that aren't defined, or that were dropped.
   - **Open questions still blocking:** an OQ whose "Blocks" column names a requirement already in design or plan.
   - **Unconfirmed defaults:** lines containing `(default, confirm)`.
4. Don't fix anything automatically. Propose the fixes and let the user decide.
