# Handoff: GTM Lab agent (state on 2026-12-01)

Uriel built this branch with Claude Code and had to leave before finishing, so this note is how the next person picks it up. Spec: [`docs/specs/001-gtm-lab-agent/`](specs/001-gtm-lab-agent/) (requirements → design → plan; task IDs T-xx come from `plan.md`). Repo rules: [`CONTRIBUTING.md`](../CONTRIBUTING.md) and [`CLAUDE.md`](../CLAUDE.md).

## State on 17 Dec

The handoff below is from 1 Dec and the rest of this file keeps that date. Since then the team app, the engine and the deploy moved a lot; epic [#102](https://github.com/bernixtersuper/GTMLAB/issues/102) (feedback of 17 Dec) tracks the work, and PRs #108 to #134 are merged. Read these first:

- Specs: [`docs/specs/README.md`](specs/README.md) has the status of 001 to 006 checked against `main`.
- Web is on Vercel and the USD 100 cap is gone ([ADR-0010](adr/0010-vercel-web-aws-agent-and-github-actions-cd.md)). Blocker 3 below (no web front end) and the Engine schema one are closed.
- Open items (state of `main`, 17 Dec):
  - [#43](https://github.com/bernixtersuper/GTMLAB/issues/43): deploy 003 to AWS ([`infra/RUNBOOK-003.md`](../infra/RUNBOOK-003.md)). Includes ADR-0010 check 3 (task role invoking Bedrock).
  - [#42](https://github.com/bernixtersuper/GTMLAB/issues/42): UI/UX pass, still to do on a real phone against the Vercel production URL.
  - [#68](https://github.com/bernixtersuper/GTMLAB/issues/68): dry run and code freeze.
  - [#69](https://github.com/bernixtersuper/GTMLAB/issues/69): AWS teardown and data retention after the event.
  - [#105](https://github.com/bernixtersuper/GTMLAB/issues/105) with PR [#109](https://github.com/bernixtersuper/GTMLAB/pull/109): rewrite the jury rubric around human work.
- Closed on `main`: #66 (Bedrock access and evals), #7 and #8 (backend and frontend epics of 003), #127 (staff and jury polish), #135 (close SSE streams on shutdown, PR #136).

## What runs where

| | Local | AWS (sa-east-1) |
| --- | --- | --- |
| How | `make up` (Docker: Postgres + agent, fake LLM), `make seed` | `make deploy` (build arm64 image, push, `terraform apply`) |
| API | http://localhost:8000 (`/docs` for Swagger) | https://d1nkxzw33fi89k.cloudfront.net (`/docs` for Swagger) |
| Login codes | `agent/scripts/seed_dev.sql` (teams `EQ1A2B`…, staff `JUR001`, `MEN001`, `ORG001`) | Random 8-character codes, stored hashed and shown once (Cuentas tab, or `make cloud-seed`, which rotates them). The organizer code is 20 characters, created by `make cloud-organizer-code` and kept in `gtmlab/organizer-code` |
| Model | fake | **bedrock** by default (`variables.tf`): Sonnet 4.6 fast, Opus 4.6 smart. The 1 Dec stack on AWS still runs fake until the next deploy |

Try it: `POST /auth/login {"code": "<code>"}` → bearer token → `POST /coach/chat {"message": "¿qué tengo que entregar?"}` (SSE), `GET /checkpoints`, `POST /decisions`, `POST /submissions`. Jurors: `GET /jury/teams`, `/jury/teams/{id}/timeline|submissions|brief`. Organizers: `/organizer/agent|teams|flags`. Full contract: design.md §4.3b.

## Done (see `git log`)

T-02 to T-08 and T-11 to T-18 from `plan.md`, built and tested offline (97 tests, `make test`, no network), plus T-19 infra deployed:

- Service skeleton, Postgres schema with an append-only decision log and row-level team isolation, code login with JWT roles.
- LLM gateway: model and effort per role, prompt caching, `llm_call` spend meter, kill switch at the cap, chat rate limit, fixed Spanish refusal text.
- Coach graph (LangGraph, Postgres checkpointer, SSE), confirm cards for decisions and submissions, manual-form fallbacks, checkpoint config without redeploy, 30-minute reminders.
- Timeline, juror rulings, advisory assessor with injection flags, cited team brief, jury Q&A, organizer panel API.
- Eval harness: `make eval SUITE=coach-socratic|voseo|injection BUDGET_USD=… [BACKEND=fake]`.
- AWS (ADR-0008 Terraform, ADR-0009 sa-east-1): VPC, internal ALB behind CloudFront (VPC origin, HTTPS on `*.cloudfront.net`), Fargate ARM64, RDS Postgres 16, Secrets Manager, Budgets alert at USD 50/80/100 filtered by tag. Details and costs: [`infra/README.md`](../infra/README.md).

## Blockers (in priority order)

1. **Bedrock access (historical, 1 Dec; resolved 17 Dec).** Defaults are now Sonnet 4.6 fast and Opus 4.6 smart (ADR-0011, #153); 5.5 is not enabled (AWS Sales only) and Bedrock rejects `temperature` (#154). `llm_backend` defaults to `bedrock`. Original text:

   **Bedrock access for Claude 5.5.** The account owner must open the Bedrock console in sa-east-1 → Model catalog → any Anthropic model → submit the **Anthropic use case form** (company, website, use case). On 2026-12-01 InvokeModel answered "use case details have not been submitted" and "anthropic.claude-haiku-5-5 is not available for this account" (also Sonnet 5.5). Check with `aws bedrock get-use-case-for-model-access --region sa-east-1`. Then:
   - `cd agent && uv run python scripts/bedrock_smoke.py` (cost < USD 0.01): checks both models with effort and with a structured-output schema on InvokeModel (T-01 verified these on mantle, not here);
   - set `llm_backend = "bedrock"` in `infra/terraform.tfvars` and run `make deploy`;
   - run the evals with a stated budget (full run ≈ USD 0.15) and paste results in a PR.
2. **Engine schema (roadmap A2/C4/D2)** for T-10 (`get_form`, `get_traction`, `run_survey`). The `team` table in migration 001 is a placeholder with the same name and key, so A2 can replace it.
3. **No web front end.** T-06 needs the Next.js chat page, decision/submission cards, jury and organizer views. Nobody is assigned yet (front 2?). The browser must call the CloudFront URL directly with `fetch` streaming (not `EventSource`), `Authorization: Bearer`. Add its origin to `extra_cors_origins` in Terraform.
4. **Knowledge base content (T-09):** rules, rubric, frameworks, FAQ. Owner not decided.

## Open questions for the team

- Staff log in with a code like teams. Is that OK for the event?
- GitHub issues for the plan tasks haven't been created (the `to-tickets` flow asks for a review first).
- The `citations` eval suite (FR-13, FR-14) isn't built; the brief and Q&A check citations at runtime.

## Cost and AWS hygiene

- Infra is about **USD 2.45/day** (≈ USD 47 through the 20 Dec teardown) against the old USD 100 cap (now an AWS budget alert; the in-app kill switch is USD 150, see RUNBOOK-003). To pause: `terraform -chdir=infra apply -var desired_count=0` and `aws rds stop-db-instance --region sa-east-1 --db-instance-identifier gtmlab`.
- The account also runs another project (`crave`) in us-east-1. Don't touch it. Everything of ours is named `gtmlab*` and tagged `project=gtmlab`.
- The local AWS CLI defaults to us-east-1; always pass `--region sa-east-1` (the scripts do).
- Run `infra/scripts/activate-cost-tag.sh` after 2 Dec so the budget can filter by tag (AWS needs ~24 h to see the tag).
- Terraform state: `s3://gtmlab-tfstate-979627728565-sae1`. `make infra-init` on a new machine; `infra/terraform.tfvars` is gitignored (`budget_email`, `budget_limit_usd`, `extra_cors_origins`).
- Teardown (T-23): see `infra/README.md`.
