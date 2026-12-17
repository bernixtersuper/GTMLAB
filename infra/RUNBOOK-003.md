# Runbook: deploy spec 003 to sa-east-1 (T-50, issue #43)

Nothing here has been run. The first AWS write is step 3, after the cost quote below is approved (ADR-0007).

## Cost quote (read from AWS on 2026-12-15, Cost Explorer and Pricing API)

**Month to date (1–15 Dec), sa-east-1, GTM Lab only: USD 32.60** of usage before credits (ELB 10.88, RDS 12.73, ECS 6.41, VPC 1.60, Secrets Manager 0.52, KMS 0.46). That is 2.45/day, as in `infra/README.md`. Whole account, gross usage 1–15 Dec: USD 70.22 (the rest is the `crave` project in us-east-1). Credits of USD 143.38 cancel it, so the net invoice is ~0. The cap below is judged on gross GTM Lab usage.

| Item added by the 003 deploy | Assumption | USD |
| --- | --- | --- |
| Second Fargate task on event night | 0.25 vCPU / 1 GB ARM64 (0.0200/h) + public IPv4 (0.005/h), up to 48 h | 1.2 |
| RDS manual snapshot before deploy | 20 GB at ~0.12/GB-month, kept to the 20 Dec teardown (upper bound; billed on used size) | 0.4 |
| Web hosting | Moved to Vercel (ADR-0010); no AWS cost | 0 |
| `make eval SUITE=classifier BUDGET_USD=0.05` | 38 Haiku calls × (1,650 in × 0.10 + 300 out × 0.50) / 1M tokens. Hard stop at 0.05 | 0.012 |
| `make eval SUITE=voseo BUDGET_USD=0.10` | 6 cases, tool loop, ~3 Haiku calls each at ~4k in / 0.4k out ≈ 0.01. PR #44 allows up to 0.05. Hard stop at 0.10 | 0.01–0.05 |
| **Evals total** | PR #44 quotes ~0.06 | **≤ 0.06** (hard stops add to 0.15) |
| Bedrock during the event (jury Q&A, market chat, classifier, assessor, brief) | 10 teams × 3 checkpoints; ~300 Haiku chat turns at ~0.01; ~30 assessor (Sonnet, ~0.027) and ~30 brief (Sonnet, ~0.036) runs; classifier ~0.0003 per distinct canvas. In-app kill switch at USD 25 | ~5 (cap 25) |
| Terraform plan changes, secrets, ALB, RDS, CloudFront | no change. The plan only replaces the task definition (new image tag) | 0 |

| | USD |
| --- | --- |
| Already spent, 1–15 Dec | 32.6 |
| Baseline 16–20 Dec (5 days × 2.45, teardown on 20 Dec) | 12.2 |
| 003 additions, expected (without Bedrock in the event) | 3.2 |
| Bedrock in the event, expected | ~5 |
| **Projected total through the event** | **~53** |
| Worst case (Bedrock reaches the 25 kill switch, 48 h of two tasks, evals at their hard stops) | ~74 |
| Cap | 100 |

Two things to know before approving:

1. **Bedrock is not usable yet.** `aws bedrock get-use-case-for-model-access --region sa-east-1` answers "You have not filled out the request form". The account owner has to submit the Anthropic use case form (handoff blocker 1). Until then the evals can't run and the stack stays on `llm_backend=fake`. Everything in 003 except the LLM classifier and the staff market chat works on `fake` (the classifier falls back to keywords).
2. **The USD 100 budget alert is blind.** Budget `gtmlab-usd-100` filters on the cost tag `project`, and that tag is `Inactive` (`ActualSpend` reads 0.0). Run `infra/scripts/activate-cost-tag.sh` (no cost). AWS needs ~24 h before it filters.

## What 003 needs in the stack (all checked against the code and a fresh image)

| Need | Where it lives | Action |
| --- | --- | --- |
| Migrations | The cloud DB is at 005 (Dec 1 image). The new image applies 006–021 on boot (`auto_migrate`, advisory lock), including 012–021 for spec 003. All additive; the two `llm_call_role_check` changes (017, 018) only widen it. | None. Tested locally by upgrading a 005 database with data. |
| 10k-persona market | `ensure_market` at boot generates it from `config/market.yaml` (seed 20261218) and inserts it once under an advisory lock. Immutable afterwards. | None. ~0.1 s and ~70 MB peak, fits the 1 GB task. |
| Config yaml | `agent/Dockerfile` copies all of `config/` to `/config` (commit 4db0433). Default paths `../config/*.yaml` resolve there from `/app`. | None. A cloud-like container with no volume booted and loaded the market. |
| Env vars | No new variable. `GTMLAB_CHECKPOINTS_PATH` is the only path set in the task definition. | None. |
| Secrets | No new secret. | None. |
| Bedrock permissions | `classifier`, `market_chat` and `jury_qa` use the fast model (Haiku 4.5, `GTMLAB_MODEL_FAST`). `assessor` and `brief` use the smart model (Sonnet 4.6, `GTMLAB_MODEL_SMART`). The task role grants the 4.x and 5.5 global profiles (ADR-0011). | None. |
| Web | Vercel (ADR-0010). `NEXT_PUBLIC_API_URL` is set there; the Vercel domain goes in `extra_cors_origins`. | See step 6. |
| Dry-run team | `make cloud-seed` now also creates `team-ensayo` ("Equipo Ensayo"). | See step 4. |

Known limits: deck uploads go to the container disk (`/var/uploads`), so they are lost on a task replace and are not shared by two tasks. The Equipo Ensayo launch can't be deleted (append-only), so the staff panels list an 11th team.

## Deploy

Run from the repo root on the merged integration branch, clean tree, AWS credentials working (`aws sts get-caller-identity`).

```sh
# 0. once per machine
make infra-init                     # terraform init against the S3 state
printf 'budget_email = "<the existing alert address>"\n' > infra/terraform.tfvars   # gitignored. Without it the plan DESTROYS the budget
infra/scripts/activate-cost-tag.sh  # so the USD 100 alert can see gtmlab spend

# 1. checks
make test && make lint

# 2. plan. Expect: aws_ecs_task_definition replaced, aws_ecs_service updated, nothing else
make infra-plan

# 3. rollback point, then the deploy: build arm64 image, push, terraform apply, wait for stable, /health
make cloud-snapshot                 # gtmlab-pre-003-<date>, waits until available
make deploy                         # migrations 006-021 and the market load run on boot (watch: aws logs tail /gtmlab/agent --follow)

# 4. codes. Rotates EVERY login code and adds team-ensayo, so run it before any code is handed out
make cloud-seed

# 5. dry run: market has 10,000 personas, one launch runs through the 003 engine
make cloud-verify
```

Step 5 passes when it prints `market loaded: 10000 personas`, then `launch ran through the engine: 003-launch-2 reach … clicks … buyers …`. That is the acceptance criterion "dry-run URL launches with the engine". It logs in as the organizer and as Equipo Ensayo with codes from the `gtmlab/demo-codes` secret. Re-running it after the launch exists only repeats the market check.

### 6. Web (Vercel) and CD (ADR-0010)

Amplify is gone (`amplify.tf` removed; nothing was ever created from it). Owner checklist, in order. Nothing has been run.

1. **Bedrock use case form, sa-east-1.** Console → Amazon Bedrock → Model access (region sa-east-1) → submit Anthropic's use case form, then make sure Haiku 5.5 and Sonnet 5.5 are available. Check: `aws bedrock get-use-case-for-model-access --region sa-east-1` (no "not filled out" error). Tracks #66.
2. **Vercel project** (already connected to the repo): Root Directory `web`, production branch `main`, framework Next.js. Values: team `bernardo-ortizs-projects`, project `gtmlab`, root directory `web`, production domain `https://gtmlab-bice.vercel.app` (no custom domain for now). Preview deployments are off: `web/vercel.json` sets `git.deploymentEnabled` to `{"**": false, "main": true}` (PR #116), so only `main` deploys.
3. **`infra/terraform.tfvars`** (gitignored), then plan and read it:
   ```hcl
   budget_email       = "<the existing alert address>"
   extra_cors_origins = ["https://gtmlab-bice.vercel.app", "http://localhost:3000"]   # already the default
   # create_github_oidc_provider = false   # only if the account already has token.actions.githubusercontent.com
   ```
   `terraform -chdir=infra plan -var image_tag=<tag now running>`. Expect: GitHub OIDC provider, role `gtmlab-github-deploy` and its policy added; the task definition replaced (the CORS list in `GTMLAB_CORS_ORIGINS` changes only if the tfvars differ from the default); the service unchanged. Nothing of `crave` appears. If it lists the Amplify app for destruction, stop and ask.
4. **`terraform apply`** (owner, after reviewing the plan): `make deploy ARGS='-var ...'` as in step 3 so the new task definition runs.
5. **GitHub → Settings → Secrets and variables → Actions → Variables:** `AWS_DEPLOY_ROLE_ARN` = `terraform -chdir=infra output -raw deploy_role_arn`, `AGENT_API_URL` = `terraform -chdir=infra output -raw api_url`. No secrets and no AWS keys are needed. **Setting `AWS_DEPLOY_ROLE_ARN` is what turns CD on:** the `deploy` job has `if: vars.AWS_DEPLOY_ROLE_ARN != ''`, so until the owner sets it after `terraform apply` the job is skipped (not failed).
6. **Vercel → Settings → Environment Variables:** `NEXT_PUBLIC_API_URL` = the `api_url` value, for Production only (previews are off). Redeploy (the value is baked in at build time).
7. **GitHub branch protection on `main`:** require the `agent` and `web` checks. The deploy role runs whatever is on `main`.
8. **Smoke test:** open the Vercel production URL, log in with a team code, open Lab → launch. Check the browser console for CORS errors. Then merge any change under `agent/` and watch Actions → deploy.

Review of web changes stays local (`make dev`); there are no preview deployments (ADR-0010).

### 7. Bedrock on (after the use case form is approved)

```sh
make db && make eval SUITE=classifier BUDGET_USD=0.05
make eval SUITE=voseo BUDGET_USD=0.10               # paste both results in the PR (CONTRIBUTING §6)
cd agent && uv run python scripts/bedrock_smoke.py  # < USD 0.01
make deploy ARGS='-var llm_backend=bedrock'         # then repeat make cloud-verify; the classifier now calls Haiku
aws logs tail /gtmlab/agent --since 10m             # after one coach turn: no AccessDeniedException = the task role works
```

### Event night

```sh
make deploy ARGS='-var desired_count=2 -var llm_backend=bedrock'
```

Use `make deploy ARGS=...`, not a bare `terraform apply -var`: the bare form resets `image_tag` to `latest`, which isn't in ECR. Keep the same `ARGS` on every later deploy or rollback, or put the values in `infra/terraform.tfvars`.

## Dry run

### Local, scripted (`make dry-run`)

Run it before the dry run on the deployed stack (15–16 Dec) and again after any change to the API or the config. It plays one compressed night through the HTTP API and costs nothing: fake LLM, no Bedrock, and a guard in the API process refuses any connection to a non-loopback address.

```sh
make dry-run                         # about 30 s; exit code 1 when any check fails
make dry-run ARGS="--keep --seed 7"  # another cast of teams; keep the database for a look
```

What it does (`agent/scripts/dry_run.py`):

- Creates a fresh `gtmlab_dryrun` database on the shared Postgres at :5433 (it drops an older one of that name), starts the API on **:8199** (not 8000 or 3000) and lets the app run its migrations. It seeds 10 teams, 2 jurors, a mentor and an organizer.
- Restarts the API at each phase with `GTMLAB_CLOCK_START` inside that phase: P1 window 1 (18 Dec 20:35), P2 window 2 (19 Dec 00:10), P3 window 3 (03:35), P4 pitches and jury (06:05), P5 event over (08:05).
- Teams come from `agent/scripts/calibration_ideas.yaml` with a seeded draw: 3 good, 3 mid and 3 bad ideas, plus one team that never gets going. All ten act at once.
- P1: rules, vertical, Lab canvas, hypotheses, encuestas with team-written options, interviews, a Social post and reactions, an influencer approach, checkpoint 1, launch 1, cases, retro. P2 and P3: pivots, an organizer-registered alliance with a shared event buy, a diario (market event), launches 2 and 3, cases, retros. P4: decks and pitches, the Galería closed then open with reactions, staff messages over SSE, an unlock for the idle team, jurors scoring all six criteria, closing the scoring, a tie-break and the slide sorpresa. P5: teams see the case rulings.
- Prints and writes `agent/dry-run-report.md`: final table (team, vertical, launches, buyers, CAC, LTV/CAC, jury total, rank), p50/p95/max per endpoint, every check with its pass and fail counts, and each failure with the request that reproduces it.

Checks that can fail the run: no 5xx anywhere (including about 80 hostile requests: NUL bytes, bad ids, oversize and malformed bodies); team isolation (every private read of every team holds only its own data, a team is refused every staff route and every foreign id, forged tokens are refused, and a team connected as the app role reads no foreign rows in private tables); append-only logs (rows hashed at each phase must be unchanged at the end, UPDATE and DELETE are refused as the app role); the jury total equals the total recomputed from the scores the script submitted; the engine puts good ideas above bad ones on average (launch 1 buyers, total buyers, jury total, rank); a double-fired launch and survey create one row; p95 per endpoint stays under `--p95-limit-ms` (default 2000); the API log has no traceback.

Options: `--seed`, `--port` (default 8199), `--db` (default `gtmlab_dryrun`), `--keep` (keep the database and uploads), `--report PATH`, `--p95-limit-ms`. Use `COMPOSE_PROJECT_NAME=gtmlab make dry-run` if `make db` has to start the compose Postgres; it reuses the container already on :5433.

It does not replace the dry run on the deployed stack: no real people, no browser, no Bedrock, no ALB or CloudFront, and the uploads go to a temp folder. Findings go to GitHub issues (label `bug`, `Part of #102`), each with the request that reproduces it.

### On the deployed stack

The deployed-stack steps are step 5 above (`make cloud-verify`) and the checklist in issue #68.

## Rollback

| Problem | Action |
| --- | --- |
| Deploy fails health checks | Nothing. The ECS circuit breaker rolls back to the previous task definition. |
| New image misbehaves | `make rollback TAG=<previous tag>` (previous image: `f635590`, or the SHA from `aws ecs describe-task-definition --task-definition gtmlab-agent`). Migrations stay applied; they are additive and the older image ignores them. |
| LLM misbehaves or costs too much | Organizer panel kill switch, or `make deploy ARGS='-var llm_backend=fake'`. The platform routers and the engine keep working. |
| Compute spend | `make deploy ARGS='-var desired_count=0'`; `aws rds stop-db-instance --region sa-east-1 --db-instance-identifier gtmlab` (restarts itself after 7 days). |
| Bad data in the DB (bad market load, wrong migration) | Rows are append-only and the persona table is immutable, so there is no down-migration. Restore the `gtmlab-pre-003-*` snapshot to a new instance (`aws rds restore-db-instance-from-db-snapshot --db-instance-identifier gtmlab-restore ...`), point the `gtmlab/database-url` secret at it, and force a new deployment. Last resort. |
| Web broken | Vercel → Deployments → previous production deployment → Promote to Production. |
| CD deployed a bad agent image | Actions → deploy → Run workflow on `main` with `image_tag` = the previous tag (list: `aws ecr describe-images --repository-name gtmlab-agent --region sa-east-1`), or `make rollback TAG=...`. A revision that fails the ALB health check is reverted by the ECS circuit breaker. |

Teardown on 20 Dec is unchanged (`infra/README.md`). Also delete the `gtmlab-pre-003-*` snapshot: `aws rds delete-db-snapshot --region sa-east-1 --db-snapshot-identifier <name>`.

## Reset after the rehearsal

Owner decision (17 Dec): the stack stays deployed; after the rehearsal on prod only the event data is reset, never the infrastructure. One command does it:

```sh
make cloud-reset CONFIRM=wipe-event-data
```

`infra/scripts/reset-event-data.sh`, in order:

1. **Guard rails.** Aborts unless `CONFIRM=wipe-event-data`; prints account, region, cluster, service, task definition and database; aborts unless the account is `979627728565` and every resource name starts with `gtmlab`; refuses on or after 2026-12-18T18:00-03:00 unless `FORCE_DURING_EVENT=1`.
2. **Snapshot.** `snapshot.sh gtmlab-pre-reset-<UTC timestamp>`, waits until it is available. This is the rollback point.
3. **Wipe.** A one-off Fargate task with the service's task definition and command `python -m gtmlab_agent.reset`, connecting with the `GTMLAB_DATABASE_URL` secret (owner role). One transaction runs `TRUNCATE ... RESTART IDENTITY CASCADE` on every table in `public` except the kept ones. A failure rolls everything back and the script stops.
4. **Restart.** `update-service --force-new-deployment` (same task definition), waits for `services-stable`, checks `/health`.
5. **Reseed and verify.** `seed.sh` (new random codes, printed once, also stored in `gtmlab/demo-codes`; the old codes stop working) and `verify.sh`.

What is wiped: teams, staff, every append-only log, launches, cash, submissions, chat state (LangGraph `checkpoints*`), live cases, and `llm_call`. **`llm_call` is the spend meter**: the kill switch sums it (`Gateway.spent_usd`, no `GTMLAB_METER_SINCE` is set in the cloud), so the rehearsal's spend no longer counts towards the USD 150. `app_flag` goes back to its defaults (agent on, scoring open, gallery closed).

What is kept, as after a fresh boot: the schema, `schema_migration`, `checkpoint_migrations`, `persona` and `market_version` (the 10,000-persona market), `checkpoint_def` and the library rows of `case_def`. A table added by a later migration is wiped by default; if it is reference data, add it to `KEEP` in `agent/src/gtmlab_agent/reset.py`.

Why TRUNCATE and not DROP DATABASE: a drop needs every connection closed (the service holds a pool, so desired count would go to 0, which is an infrastructure change), a session on another database, and a full re-migration and market load. TRUNCATE is one transaction, needs no downtime coordination, and leaves the persona table untouched. It does not fire row-level triggers, so the append-only triggers are never disabled; the task checks they are unchanged before it commits.

`verify.sh` launches once for `team-ensayo` ("Equipo Ensayo"), so that team has one launch after the reset, as after any deploy. Don't hand its code to a real team.

Rollback: restore `gtmlab-pre-reset-*` to a new instance and point the `gtmlab/database-url` secret at it, as in the "Bad data in the DB" row below. Delete the snapshot on 20 Dec with the others.

Local equivalent: `make reset-local CONFIRM=wipe-event-data [LOCAL_DB=gtmlab]` runs the same code on the compose Postgres (it empties your local teams). Tested by `agent/tests/test_156_reset_event_data.py`. Never run the script against AWS to try it out.
