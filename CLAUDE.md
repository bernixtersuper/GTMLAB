# GTM Lab

Go-to-market simulator plus coaching agent for Tech Trek, Picanthon y Talo (18–19 Dec 2026). See `README.md` and `docs/`.

## How we work: spec-driven development

- Run the `sdd` skill for any new feature or change of scope. The flow is grill → `requirements.md` → `design.md` → `plan.md` → tickets → TDD. Details are in `docs/specs/README.md`.
- Requirement IDs (BR, FR, NFR, C, A, OQ) are permanent. Code, tests, tickets and design sections cite them. Run `spec-trace` before closing a spec stage.
- A decision that is hard to reverse, surprising, and a real trade-off goes in `docs/adr/` (format: `domain-modeling` skill). Domain terms go in `GLOSSARY.md`.
- Specs, code and identifiers are in English. Product copy (agent replies, UI) is in Rioplatense Spanish with voseo.
- Stack (ADR-0002, 0006, 0007, 0009, 0011, [0010](docs/adr/0010-vercel-web-aws-agent-and-github-actions-cd.md)): AWS sa-east-1. Next.js on Vercel, not Amplify (ADR-0010). Python FastAPI + LangGraph on ECS Fargate, RDS Postgres, Claude through Bedrock global inference profiles (Sonnet 4.6 fast and Opus 4.6 smart until 5.5 is enabled for the account, [ADR-0011](docs/adr/0011-fallback-to-claude-haiku-4-5-and-sonnet-4-6-until-5-5-is-enabled.md); models set by `GTMLAB_MODEL_FAST` / `GTMLAB_MODEL_SMART`). The USD 100 cap of ADR-0007 was lifted by the owner on 17 Dec (ADR-0010).

## Repo rules (full text: `CONTRIBUTING.md`)

- Commits and PR titles use Conventional Commits: `<type>(<scope>): <subject>`, ≤ 72 chars, lower-case subject, no trailing period. Requirement IDs go in a `Refs:` footer. Spec/ADR changes are committed separately from code. The `.githooks/commit-msg` hook enforces this.
- Never commit to `main`. Work on `<author>/<slug>` branches; PRs are squash-merged.
- `make test` must never reach the network or Bedrock. Use the fake LLM.
- Changing `prompts/`, tool descriptions or model/effort settings requires running the affected eval suites (`make eval SUITE=… BUDGET_USD=…`) and pasting results into the PR.
- The USD 100 cap is lifted (owner, 17 Dec; see ADR-0010); the in-app spend kill switch starts at USD 150 and organizers can raise it from the panel up to USD 400 (#162), warnings at 80% and 95%. Still say the expected cost before running evals or creating AWS resources. All infrastructure goes through Terraform in `infra/` plus AWS CLI scripts (ADR-0008).

## Non-negotiables

- The market engine is deterministic. No LLM decides who buys, conversion or traction (ADR-0001).
- A human juror rules on checkpoints. The agent's assessment is advisory only (ADR-0004).
- The decision log is append-only.
- Team isolation is enforced server-side.

## Agent skills

### Issue tracker

GitHub Issues on `bernixtersuper/GTMLAB` via `gh`. Tickets cite their spec and requirement IDs. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
