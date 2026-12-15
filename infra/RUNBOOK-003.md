# Runbook: deploy spec 003 to sa-east-1 (T-50, issue #43)

Nothing here has been run. The first AWS write is step 3, after the cost quote below is approved (ADR-0007).

## Cost quote (read from AWS on 2026-12-15, Cost Explorer and Pricing API)

**Month to date (1–15 Dec), sa-east-1, GTM Lab only: USD 32.60** of usage before credits (ELB 10.88, RDS 12.73, ECS 6.41, VPC 1.60, Secrets Manager 0.52, KMS 0.46). That is 2.45/day, as in `infra/README.md`. Whole account, gross usage 1–15 Dec: USD 70.22 (the rest is the `crave` project in us-east-1). Credits of USD 143.38 cancel it, so the net invoice is ~0. The cap below is judged on gross GTM Lab usage.

| Item added by the 003 deploy | Assumption | USD |
| --- | --- | --- |
| Second Fargate task on event night | 0.25 vCPU / 1 GB ARM64 (0.0200/h) + public IPv4 (0.005/h), up to 48 h | 1.2 |
| RDS manual snapshot before deploy | 20 GB at ~0.12/GB-month, kept to the 20 Dec teardown (upper bound; billed on used size) | 0.4 |
| Amplify Hosting, web (sa-east-1) | ~15 builds × 4 min at 0.01/min, SSR compute 0.0000556/GB-s, 0.15/GB out for ~3 GB, ~0.3 GB stored | 1.5 |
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
| Secrets | No new secret. Amplify needs a GitHub token to clone the repo (below). | Optional token. |
| Bedrock permissions | `classifier` and `market_chat` use Haiku 5.5 and `jury_qa` Haiku. `assessor` and `brief` use Sonnet 5.5. The task role already grants exactly those two global profiles. | None. |
| Web | Not deployed anywhere (`aws amplify list-apps` is empty). New `infra/amplify.tf` creates the Amplify app only when `web_repository` is set. It bakes `NEXT_PUBLIC_API_URL` and adds the site to the API's CORS origins. | See step 6. |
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

### 6. Web (Amplify), optional until the front end is hosted

```sh
export TF_VAR_web_access_token=<GitHub PAT with repo read>
make deploy ARGS='-var web_repository=https://github.com/bernixtersuper/GTMLAB -var web_branch=<branch to serve>'
terraform -chdir=infra output web_url
```

Add the same two `-var` values to `infra/terraform.tfvars` (the token stays in the environment) so later applies keep the app. Amplify builds from `web/` with `NEXT_PUBLIC_API_URL` set to the CloudFront API URL; the deploy also adds the Amplify URL to `GTMLAB_CORS_ORIGINS`. Open `web_url`, log in with a team code, and open Lab → launch. Next 16 SSR on Amplify is untested here. If the build fails, Vercel works with the same single variable (`NEXT_PUBLIC_API_URL` = `terraform -chdir=infra output -raw api_url`) plus `-var 'extra_cors_origins=["https://<vercel domain>"]'`.

### 7. Bedrock on (after the use case form is approved)

```sh
make db && make eval SUITE=classifier BUDGET_USD=0.05
make eval SUITE=voseo BUDGET_USD=0.10               # paste both results in the PR (CONTRIBUTING §6)
cd agent && uv run python scripts/bedrock_smoke.py  # < USD 0.01
make deploy ARGS='-var llm_backend=bedrock'         # then repeat make cloud-verify; the classifier now calls Haiku
```

### Event night

```sh
make deploy ARGS='-var desired_count=2 -var spend_cap_usd=25 -var llm_backend=bedrock'
```

Use `make deploy ARGS=...`, not a bare `terraform apply -var`: the bare form resets `image_tag` to `latest`, which isn't in ECR. Keep the same `ARGS` on every later deploy or rollback, or put the values in `infra/terraform.tfvars`.

## Rollback

| Problem | Action |
| --- | --- |
| Deploy fails health checks | Nothing. The ECS circuit breaker rolls back to the previous task definition. |
| New image misbehaves | `make rollback TAG=<previous tag>` (previous image: `f635590`, or the SHA from `aws ecs describe-task-definition --task-definition gtmlab-agent`). Migrations stay applied; they are additive and the older image ignores them. |
| LLM misbehaves or costs too much | Organizer panel kill switch, or `make deploy ARGS='-var llm_backend=fake'`. The platform routers and the engine keep working. |
| Compute spend | `make deploy ARGS='-var desired_count=0'`; `aws rds stop-db-instance --region sa-east-1 --db-instance-identifier gtmlab` (restarts itself after 7 days). |
| Bad data in the DB (bad market load, wrong migration) | Rows are append-only and the persona table is immutable, so there is no down-migration. Restore the `gtmlab-pre-003-*` snapshot to a new instance (`aws rds restore-db-instance-from-db-snapshot --db-instance-identifier gtmlab-restore ...`), point the `gtmlab/database-url` secret at it, and force a new deployment. Last resort. |
| Amplify web broken | Remove the `web_*` variables and apply (destroys only the Amplify app), or point users at the API `/docs`. |

Teardown on 20 Dec is unchanged (`infra/README.md`). Also delete the `gtmlab-pre-003-*` snapshot: `aws rds delete-db-snapshot --region sa-east-1 --db-snapshot-identifier <name>`.
