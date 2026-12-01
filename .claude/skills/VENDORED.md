# Vendored skills

Copied from [mattpocock/skills](https://github.com/mattpocock/skills) at commit `fe3b143d813e0d9f0b22531e4e4c5f239745d643` (2026-11-30), MIT (see `POCOCK-LICENSE`). Reviewed before import: prompt-only, no network calls.

| Skill | Used for |
| --- | --- |
| grill-me / grilling | Interview rounds before each spec stage |
| grill-with-docs, domain-modeling | Grilling that also writes `GLOSSARY.md` and `docs/adr/` |
| codebase-design | Module/seam vocabulary for design.md |
| tdd | Red→green per ticket, at agreed seams |
| to-tickets | plan.md → GitHub issues with blocking edges |
| implement-spec | Executes tickets with subagents on an integration branch |
| diagnosing-bugs | Debug loop (dry run, 15–16 Dec) |
| handoff | Session handoff docs |
| setup-matt-pocock-skills | Re-run to change issue tracker/domain layout |

Not imported: `code-review` (collides with Claude Code's built-in `/code-review`), `to-spec` (replaced by our `docs/specs` flow, see the `sdd` skill).

## diagram-design

Copied from [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) at commit `8007a1d6b5c758f6c7eeb41e2aa0950e969bc0f9` (2026-12-01), MIT (see `DIAGRAM-DESIGN-LICENSE`). Used for everything in `docs/diagrams/`. We copied `SKILL.md`, `references/`, `scripts/` and only the light-skin templates and examples from `assets/`; the dark, full and animated variants and the gallery page were left out. Its scripts run locally, and the generated HTML loads Google Fonts. We use the default skin, so the skill's first-run style question can be answered "keep default".

Our own skills: `sdd`, `spec-trace`.

To update: re-clone, diff against this folder, review, bump the commit above.
