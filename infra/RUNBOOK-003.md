# Runbook: deploy spec 003 to sa-east-1 (T-50, issue #43)

The 001 stack from 1 Dec is still running (the CloudFront `/health` answers and serves the 1 Dec image). What this runbook has not applied yet is the 003 image and the ADR-0010 changes: OIDC, the deploy role, the new env vars and the task-role Bedrock policy. The first AWS write is step 3, after the cost quote below is approved.

## Cost quote (read from AWS on 2026-12-15, Cost Explorer and Pricing API)

**Month to date (1–15 Dec), sa-east-1, GTM Lab only: USD 32.60** of usage before credits (ELB 10.88, RDS 12.73, ECS 6.41, VPC 1.60, Secrets Manager 0.52, KMS 0.46). That is 2.45/day, as in `infra/README.md`. Whole account, gross usage 1–15 Dec: USD 70.22 (the rest is the `crave` project in us-east-1). Credits of USD 143.38 cancel it, so the net invoice is ~0. The cap below is judged on gross GTM Lab usage.

| Item added by the 003 deploy | Assumption | USD |
| --- | --- | --- |
| Second Fargate task on event night | Not planned: the event stays at `desired_count=1` (uploads are per task, see Event night). It would cost 0.25 vCPU / 1 GB ARM64 (0.0200/h) + public IPv4 (0.005/h), up to 48 h | 0 (1.2 if used) |
| RDS manual snapshot before deploy | 20 GB at ~0.12/GB-month, kept to the 20 Dec teardown (upper bound; billed on used size) | 0.4 |
| Web hosting | Moved to Vercel (ADR-0010); no AWS cost | 0 |
| Evals on Sonnet 4.6 / Opus 4.6 (#153, #154) | Already run: classifier 0.926 (gate 0.90), survey_options 1.0, voseo, wording, case_assessor and injection 1.0. A full rerun stays under USD 5 (ADR-0011) | 0 left to spend |
| Bedrock during the event (jury Q&A, market chat, classifier, assessor, brief) | Fast model Sonnet 4.6 (3 / 15 per MTok in/out), smart model Opus 4.6 (5 / 25), 1.7 times Sonnet per token. 10 teams × 3 checkpoints, ~300 chat turns, ~30 assessor and ~30 brief runs. Estimate from ADR-0011 prices; the meter shows the real number | **25–45**, ~35 expected (kill switch 150). Calculation below |
| Terraform plan changes, secrets, ALB, RDS, CloudFront | no change. The plan only replaces the task definition (new image tag) | 0 |

| | USD |
| --- | --- |
| Already spent, 1–15 Dec | 32.6 |
| Baseline 16–20 Dec (5 days × 2.45, teardown on 20 Dec) | 12.2 |
| 003 additions, expected (snapshot, without Bedrock in the event) | 0.4 |
| Bedrock in the event, expected | 25–45 |
| **Projected total through the event** | **~70–90** |
| Worst case (Bedrock reaches the in-app kill switch of USD 150) | ~195 |

Event Bedrock estimate (10 teams, one night, prices from `llm/pricing.py`: Sonnet 4.6 3 / 15, Opus 4.6 5 / 25 USD per MTok in / out; token counts are assumptions, the real number comes from the meter):

| Role (model) | Calls | Tokens per call (in / out) | USD |
| --- | --- | --- | --- |
| assessor (Opus) | 30 (10 teams × 3 checkpoints) | 12k / 5k with thinking = 0.185 | 5.6 |
| brief (Opus) | 30 | 15k / 5k = 0.20 | 6.0 |
| jury_qa (Opus, tool loop) | ~40 questions × 3 calls | 6k / 0.8k = 0.05 | 6.0 |
| case_assessor (Opus) | ~30 | 5k / 1.5k = 0.0625 | 1.9 |
| market_chat (Sonnet, tool loop) | ~300 turns × 3 calls | 4k / 0.4k = 0.018 | 16.2 |
| classifier, survey_options, case_wording, influencer (Sonnet) | ~500, cached by input hash | 1.7k / 0.3k = 0.0096 | 4.8 |

The rows sum to 40.5. With half the market chat turns it is 32.4. Expected ~35, range USD 25–45; ADR-0011 uses the same one. This replaces the earlier USD 30–60 (ADR-0011) and USD 15–40 (first runbook draft).

The in-app kill switch (`spend_cap_usd`, USD 150) stops LLM calls and the organizer panel warns at 80% (USD 120). It replaces the USD 25 switch and the USD 100 cap of the first quote (ADR-0010, ADR-0011). The meter counts every Bedrock call from the start of the `llm_call` log, so smoke tests and rehearsal on the deployed stack count toward the 150.

Two things to know before approving:

1. **Bedrock works for the models in use.** Sonnet 4.6 and Opus 4.6 are enabled and the evals pass (#66, #153, #154). 5.5 is not enabled (AWS Sales only) and Bedrock rejects `temperature` (#154). `llm_backend` defaults to `bedrock` in `variables.tf`, so the first `make deploy` turns Bedrock on unless `infra/terraform.tfvars` sets `llm_backend = "fake"`. Remove any leftover `fake` from the 1 Dec handoff, or keep it on purpose. The only check left is ADR-0010 check 3: the task role invoking Bedrock from ECS (§7).
2. **The AWS budget alert is still USD 100 and was blind.** Budget `gtmlab-usd-100` (`infra/budget.tf`) filters on the cost tag `project`, which was `Inactive` (`ActualSpend` read 0.0). Run `infra/scripts/activate-cost-tag.sh` (no cost; AWS needs ~24 h before it filters). The alert limit is below the in-app cap of USD 150, so it would fire before the app stops spending. Recommendation: set `budget_limit_usd = 200` in `infra/terraform.tfvars` (variable added in `variables.tf`, default stays 100; the notifications stay at absolute USD 50/80/100, so the 100 mail still arrives). The resource name stays `gtmlab-usd-100`; changing the limit updates it in place.

## What 003 needs in the stack (all checked against the code and a fresh image)

| Need | Where it lives | Action |
| --- | --- | --- |
| Migrations | The cloud DB is at 005 (Dec 1 image). The new image applies 006–021 on boot (`auto_migrate`, advisory lock), including 012–021 for spec 003. All additive; the two `llm_call_role_check` changes (017, 018) only widen it. | None. Tested locally by upgrading a 005 database with data. |
| 10k-persona market | `ensure_market` at boot generates it from `config/market.yaml` (seed 20261218) and inserts it once under an advisory lock. Immutable afterwards. | None. ~0.1 s and ~70 MB peak, fits the 1 GB task. |
| Config yaml | `agent/Dockerfile` copies all of `config/` to `/config` (commit 4db0433). Default paths `../config/*.yaml` resolve there from `/app`. | None. A cloud-like container with no volume booted and loaded the market. |
| Env vars | New in the task definition: `GTMLAB_MODEL_FAST`, `GTMLAB_MODEL_SMART`, `GTMLAB_SPEND_CAP_USD=150`, `GTMLAB_LLM_BACKEND=bedrock` and the CORS list. | Read in the plan (step 6 of the checklist). |
| Secrets | No new secret. | None. |
| Bedrock permissions | `classifier`, `market_chat` and the other fast roles (`infra/variables.tf`) use the fast model (Sonnet 4.6, `GTMLAB_MODEL_FAST`). `assessor`, `brief`, `jury_qa` and `case_assessor` use the smart model (Opus 4.6, `GTMLAB_MODEL_SMART`). The task role grants the 4.x and 5.5 global profiles (ADR-0011). | None. |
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

Step 5 passes when it prints `market loaded: 10000 personas`, then `launch ran through the engine: 003-launch-2 reach … clicks … buyers …`. That is the acceptance criterion "dry-run URL launches with the engine". It logs in as the organizer with the code from the `gtmlab/organizer-code` secret and gets a fresh code for Equipo Ensayo from the API. Re-running it after the launch exists only repeats the market check.

### 6. Web (Vercel) and CD (ADR-0010)

Amplify is gone (`amplify.tf` removed; nothing was ever created from it). Owner checklist, in order. Nothing has been run.

1. **Bedrock use case form, sa-east-1.** Submitted on 17 Dec; Sonnet 4.6 and Opus 4.6 are enabled, 5.5 is not (AWS Sales). Check: `aws bedrock get-use-case-for-model-access --region sa-east-1` (no "not filled out" error). Tracks #66.
2. **Vercel project** (already connected to the repo): Root Directory `web`, production branch `main`, framework Next.js. Values: team `bernardo-ortizs-projects`, project `gtmlab`, root directory `web`, production domain `https://gtmlab-bice.vercel.app` (no custom domain for now). Preview deployments are off: `web/vercel.json` sets `git.deploymentEnabled` to `{"**": false, "main": true}` (PR #116), so only `main` deploys.
3. **`infra/terraform.tfvars`** (gitignored), then plan and read it:
   ```hcl
   budget_email       = "<the existing alert address>"
   budget_limit_usd   = 200   # AWS budget alert; the default 100 is below the in-app cap of 150
extra_cors_origins = ["https://gtmlab-bice.vercel.app"]   # production only. The variable default still lists http://localhost:3000
   # create_github_oidc_provider = false   # only if the account already has token.actions.githubusercontent.com
   ```
   `terraform -chdir=infra plan -var image_tag=<tag now running>` (not a bare `make infra-plan`: it plans `image_tag=latest`). Expect: GitHub OIDC provider, role `gtmlab-github-deploy` and its policy added; the task definition replaced (new `MODEL_FAST`, `MODEL_SMART`, spend cap, `LLM_BACKEND=bedrock`; the CORS list in `GTMLAB_CORS_ORIGINS` changes only if the tfvars differ from the default); the service unchanged. Nothing of `crave` appears. If it lists the Amplify app for destruction, stop and ask.
4. **`terraform apply`** (owner, after reviewing the plan): `make deploy ARGS='-var ...'` as in step 3 so the new task definition runs.
5. **GitHub → Settings → Secrets and variables → Actions → Variables:** `AWS_DEPLOY_ROLE_ARN` = `terraform -chdir=infra output -raw deploy_role_arn`, `AGENT_API_URL` = `terraform -chdir=infra output -raw api_url` (set both: the deploy health step curls `AGENT_API_URL`). No secrets and no AWS keys are needed. **Setting `AWS_DEPLOY_ROLE_ARN` is what turns CD on:** the `deploy` job has `if: vars.AWS_DEPLOY_ROLE_ARN != ''`, so until the owner sets it after `terraform apply` the job is skipped (not failed).
6. **Vercel → Settings → Environment Variables:** `NEXT_PUBLIC_API_URL` = the `api_url` value, for Production only (previews are off). Redeploy (the value is baked in at build time). On 17 Dec the live bundle at gtmlab-bice.vercel.app still contained `http://localhost:8000`; check the bundle again after the redeploy.
7. **GitHub branch protection on `main`:** require the `agent` and `web` checks. Not set on 17 Dec (the API answers 404). The deploy role runs whatever is on `main`, so set it before CD is on.
8. **Smoke test:** open the Vercel production URL, log in with a team code, open Lab → launch. Check the browser console for CORS errors. Then merge any change under `agent/` and watch Actions → deploy.

Review of web changes stays local (`make dev`); there are no preview deployments (ADR-0010).

### 7. Bedrock (default `bedrock`; evals already pass)

`llm_backend` defaults to `bedrock`, so step 3 of the deploy turns it on. The evals on Sonnet 4.6 and Opus 4.6 passed (#66). What is left is ADR-0010 check 3, through the task role:

```sh
make cloud-verify                                   # market + one launch through the engine
# trigger one LLM path (classifier on a Lab save, or a jury Q&A), then:
aws logs tail /gtmlab/agent --since 10m             # no AccessDeniedException = the task role works
```

To re-run the evals (about USD 0.1 to 5): `make db && make eval SUITE=classifier BUDGET_USD=0.50`, and paste the result in the PR (CONTRIBUTING §6). If the task role fails, `make deploy ARGS='-var llm_backend=fake'` is the fallback.

### Event night

```sh
make deploy ARGS='-var llm_backend=bedrock'   # stays at desired_count=1
```

- **Stay at `desired_count=1`.** Uploads go to the container disk of each task and are not shared, so with 2 tasks a deck or Galería deck download can 404. SSE is polled from the DB, so it doesn't need 2 tasks. Local p95 max was 612 ms. Go to 2 only if uploads move to S3.
- **Unset `AWS_DEPLOY_ROLE_ARN` during the event** (GitHub → Actions variables). Every agent deploy replaces the task, and the decks in `/var/uploads` are lost. Set it again after the event.
- **Both Actions variables matter:** `AWS_DEPLOY_ROLE_ARN` turns CD on, and `AGENT_API_URL` is needed by the health step of `deploy.yml`.
- **Vercel `NEXT_PUBLIC_API_URL`** must point at the `api_url` value before the event (see step 6 above).
- **Branch protection on `main`** (`agent` and `web` required) before CD is enabled.
- **Code freeze:** tag `main` (for example `event-2026-12-18`) and record the tag as the rollback target.

### Si se llega al tope

The in-app spend cap (`GTMLAB_SPEND_CAP_USD`, 150) pauses the agent, never the game: the market engine is deterministic, so only the LLM features fall back (#162). **Do not redeploy to change it.** A deploy replaces the task and loses the uploads on its disk.

1. The organizer panel (Agente) warns at 80% and 95% of the cap. At 95% it also shows a toast and sends one urgent staff message that only organizers read.
2. Raise the cap from the panel: "Subir tope" with +50, +100 or a custom value, plus a reason. It takes effect within 5 seconds, writes an `audit_event` row (`spend_cap_raised`, with from, to and reason) and never goes above `GTMLAB_SPEND_CAP_MAX_USD` (default 400; changing that ceiling does need a deploy). The cap only goes up.
3. Raising the cap does not turn the agent on. After it, press "Prender el agente". The switch refuses while spend is still at or over the cap (409), so it never flips back by itself.
4. The effective cap lives in `app_flag.spend_cap_usd`. `GTMLAB_SPEND_CAP_USD` only seeds it on the first boot, and `make cloud-reset` deletes it so the next boot seeds it again.

If the agent stays off, these fall back and the game keeps running (each answers 200 with the note "La IA está pausada por la organización; el juego sigue"):

| LLM path | While off |
| --- | --- |
| Canvas classifier | keyword classifier |
| Case wording | deterministic narrative |
| Survey options | keyword classifier |
| Influencer reply wording | template reply |
| Jury brief | cached brief if one exists, else "Resumen no disponible" |
| Jury Q&A | the chat shows the note; the timeline and achievements stay |
| Assessor (checkpoints) | no suggestion; the submission is saved and the juror rules |
| Case assessor | "Sugerencia no disponible: decidí con la evidencia." (jurors and organizers only) |
| Market chat (organizer) | the chat shows the note; `POST /organizer/market/query` keeps working |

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

**`dry_run.py` is local-only.** It has no `--base-url`: it hardcodes `http://127.0.0.1:{port}`, creates and drops its own database, seeds with SQL, restarts the API with `GTMLAB_CLOCK_START`, blocks non-loopback sockets and reads tables directly. The run on the deployed stack is manual: people in browsers with the `team-ensayo` and staff codes, p95 from the ALB or CloudWatch, spend from the organizer panel.

**Data pollution warning.** Logs are append-only and there is no reset. Staff actions (diario market events, alliances, closing the scoring, tie-break, slide sorpresa, opening the Galería) and launches by real teams become part of the event data for good. Decide before the run:

1. Keep the run to `team-ensayo` plus read-only staff views. Nothing to clean up, except the 11th team that stays listed.
2. Do a full rehearsal, then wipe the database. This is destructive and needs the owner's explicit approval: drop and recreate the `gtmlab` database in a one-off task, force a new deployment (migrations and market load), then `make cloud-seed` and `make cloud-verify`. Take `make cloud-snapshot` first.

## Rollback

| Problem | Action |
| --- | --- |
| Deploy fails health checks | Nothing. The ECS circuit breaker rolls back to the previous task definition. |
| New image misbehaves | `make rollback TAG=<previous tag>` (previous image: `f635590`, or the SHA from `aws ecs describe-task-definition --task-definition gtmlab-agent`). Migrations stay applied and are additive, **except 033 (#157)**: it moves every login code to a hash, so an image from before it cannot log anyone in. Rolling back past the #157 deploy means the RDS snapshot taken before it (`make cloud-snapshot`) restored as in the "Bad data in the DB" row, plus the previous image. Image-only rollback is not enough. |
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
5. **Reseed and verify.** `seed.sh` (new random 8-character codes, printed once and kept nowhere else; the old codes stop working) and `verify.sh`.

What is wiped: teams, staff, every append-only log, launches, cash, submissions, chat state (LangGraph `checkpoints*`), live cases, and `llm_call`. **`llm_call` is the spend meter**: the kill switch sums it (`Gateway.spent_usd`, no `GTMLAB_METER_SINCE` is set in the cloud), so the rehearsal's spend no longer counts towards the USD 150. `app_flag` goes back to its defaults (agent on, scoring open, gallery closed).

What is kept, as after a fresh boot: the schema, `schema_migration`, `checkpoint_migrations`, `persona` and `market_version` (the 10,000-persona market), `checkpoint_def` and the library rows of `case_def`. A table added by a later migration is wiped by default; if it is reference data, add it to `KEEP` in `agent/src/gtmlab_agent/reset.py`.

Why TRUNCATE and not DROP DATABASE: a drop needs every connection closed (the service holds a pool, so desired count would go to 0, which is an infrastructure change), a session on another database, and a full re-migration and market load. TRUNCATE is one transaction, needs no downtime coordination, and leaves the persona table untouched. It does not fire row-level triggers, so the append-only triggers are never disabled; the task checks they are unchanged before it commits.

`verify.sh` launches once for `team-ensayo` ("Equipo Ensayo"), so that team has one launch after the reset, as after any deploy. Don't hand its code to a real team.

Rollback: restore `gtmlab-pre-reset-*` to a new instance and point the `gtmlab/database-url` secret at it, as in the "Bad data in the DB" row below. Delete the snapshot on 20 Dec with the others.

Local equivalent: `make reset-local CONFIRM=wipe-event-data [LOCAL_DB=gtmlab]` runs the same code on the compose Postgres (it empties your local teams). Tested by `agent/tests/test_156_reset_event_data.py`. Never run the script against AWS to try it out.

## Códigos para el evento (#157)

Codes are stored hashed; nobody can read one back. A code is shown once, when it is created or rotated. Rotating or disabling an account closes all of its open sessions. The service runs as production unless `GTMLAB_ENV=local` is set, so a missing variable never accepts the public dev codes, and production refuses every code shorter than 8 characters.

**Go-live order (the deploy that ships #157)**

1. `make cloud-snapshot`. Migration 033 moves every code to a hash; an older image cannot log in against it, so this snapshot plus the previous image is the only rollback.
2. `make deploy` (terraform apply: the `gtmlab/organizer-code` secret, `GTMLAB_ENV=production`; `gtmlab/demo-codes` is deleted, so the old plain codes are gone). Then let CD ship the image from `main` (or run the deploy workflow), so the running task definition has `GTMLAB_ENV`.
3. After the deploy every old session and every 6-character seed code is dead (migration 033 bumps each account's session version and production refuses short codes). The organizer cannot log in yet.
4. `make cloud-organizer-code` creates the organizer code (20 characters, `XXXX-XXXX-XXXX-XXXX-XXXX`) and prints it once. The script hashes it on your machine: only the hash reaches the ECS task, so it is not in CloudTrail or CloudWatch. The plain code is kept in Secrets Manager. Recover it with `aws secretsmanager get-secret-value --region sa-east-1 --secret-id gtmlab/organizer-code --query SecretString --output text`.
5. Log in at `/staff` as the organizer, open **Cuentas** and press **Rotar todo (equipos y staff)**. The list shows once: copy it or print it, hand each team its code and give the jurors and the mentor theirs. (`make cloud-seed` does the same from the CLI and prints the codes once; it is only needed on a fresh database.)
6. `make cloud-verify`. It logs in as the organizer and takes a fresh code for Equipo Ensayo from the API.
   Then check the client IP the limiter sees: try one wrong code from your own machine and look at the newest `login_failed` row (`select input from audit_event where kind = 'login_failed' order by id desc limit 1`, through the reset-style one-off task or the RDS query path you use). `input.ip` must be your public IP. If it is a `10.x` address or a CloudFront address, the `X-Forwarded-For` assumption is wrong: stop and fix it before doors open, because all viewers would share one limit.
7. **At doors open, mark the venue network.** Almost everyone will be on the venue wifi, so they share one public IP and the normal per-IP login limit would act as a global limit. Connect your laptop to the venue wifi, open `/staff` > Cuentas > **Red del evento** and press **Marcar mi red actual como red del evento** (check that "Tu IP ahora" is the venue's public IP). If you know the IP beforehand, set `trusted_networks = "<ip>/32"` in the tfvars instead (`GTMLAB_TRUSTED_NETWORKS`). Inside that network the limit is 300 failures per 5 minutes per IP plus the normal limit per device (the web sends a random `X-Device-Id`), blocks start at 30 s and double up to 2 minutes, and a block keeps the attempts that caused it, so the real rate stays 300 per 5 minutes. Only ranges of /24 (IPv4) or /48 (IPv6) and narrower are accepted (`0.0.0.0/0` and `10.0.0.0/8` are refused). The admin code keeps its strict limit there too. The list shows the failed logins each network saw in the last 5 minutes; **Sacar** removes it.
8. Rotate the organizer code again after the event (`make cloud-organizer-code`).

Rehearsals: after any rehearsal, rotate everything again so the event codes are new.

**On the night**

- A team lost its code: Cuentas, row of the team, **Nuevo código**. Give it the new code; the old one and its sessions stop working.
- Add a juror or mentor: Cuentas, **Nuevo jurado / mentor**, name and role, **Crear cuenta**. Write down the code from the dialog and hand it over. The new juror can score right away; team totals average only the jurors who scored a full sheet, so someone who joins late does not need to review every team.
- A code leaked or someone left: **Desactivar** on the row (or **Nuevo código** to replace it). Disabling keeps the scores and messages of that person. **Reactivar** undoes it. Open message streams close when the session is revoked.
- Logins are rate limited **per IP** (IPv6 per /64; the venue network from step 7 gets the looser limits above): 30 wrong codes in 5 minutes, then a 60 s block that doubles each time the same IP trips it again. Right codes are not counted, so other people's mistakes only matter when they share your public address (venue wifi, carrier NAT): if that address trips the limit, everyone behind it gets 429 until the block ends (about a minute, retries during the block do not extend it). The admin code allows 5 wrong tries per 15 minutes per IP and the right admin code always works. The Cuentas tab shows failed logins and raises an alert on a flood (120 failed logins in a minute) or on wrong tries at the admin code.
- The limiter is in the memory of one task, so the event stays at `desired_count=1`. With two tasks the limits would be per task and a user could see 429 from one and 401 from the other.
- The organizer account cannot be created, rotated or disabled from the app, only with `make cloud-organizer-code`. Its sessions last 12 hours.

Follow-up, not built: a second factor (TOTP) for the organizer.
