# infra: GTM Lab on AWS (Terraform + AWS CLI, ADR-0008, ADR-0009)

Everything for spec 001 design §8 in **sa-east-1 (São Paulo)**, the closest region to Argentina (ADR-0009), tagged `project=gtmlab`. The account also runs another project (`crave`); it lives in us-east-1, nothing here references or changes its resources, and every name starts with `gtmlab`. The AWS CLI default region on the dev machine is us-east-1, so the scripts export `AWS_REGION` from Terraform.

```
browser ──HTTPS──▶ CloudFront (*.cloudfront.net) ──VPC origin──▶ internal ALB (private subnets, idle 300 s)
                                                                    │
                                     Fargate ARM64 task (public subnet, public IP for egress, no NAT)
                                       ├──▶ RDS Postgres 16 db.t4g.micro (private subnets, not public)
                                       └──▶ bedrock-runtime sa-east-1, global.* inference profiles (task role: Haiku 4.5, Sonnet 4.6, Opus 4.6, Haiku/Sonnet 5.5; ADR-0011)
```

## Cost (sa-east-1 on-demand from the Pricing API, 2026-12-01; quoted before creation per CLAUDE.md)

| Item | Unit price | USD / month |
| --- | --- | --- |
| ALB (internal) | 0.034/h + 0.011/LCU-h | ~25.5 |
| RDS db.t4g.micro + 20 GB gp3, 7-day PITR | 0.034/h + 0.219/GB-mo | ~29 |
| Fargate ARM64 0.25 vCPU / 1 GB, 1 task | 0.0557/vCPU-h + 0.00612/GB-h | ~14.5 |
| Public IPv4 for the task | 0.005/h | ~3.6 |
| Secrets Manager (2 secrets) | 0.40/secret | 0.80 |
| CloudWatch Logs, ECR, S3 state, CloudFront (free tier), Budgets | | < 1.5 |
| **Infrastructure total** | | **~75 (≈ 2.45/day)** |
| Bedrock (Sonnet 4.6 fast, Opus 4.6 smart, in-app cap USD 150; ADR-0011) | Sonnet 4.6 3 / 15, Opus 4.6 5 / 25 per MTok | ~0.1 per coach turn |

From 1 Dec to the 20 Dec teardown that's about **USD 47** of infrastructure, (the USD 100 cap of ADR-0007 was lifted by ADR-0010); us-east-1 would have been ~USD 30. To save while idle: `desired_count=0` (-0.47/day) and `aws rds stop-db-instance --db-instance-identifier gtmlab` (-0.82/day, auto-restarts after 7 days).

## First deploy

```sh
make infra-init                                      # state bucket (S3) + terraform init
echo 'budget_email = "you@example.com"' > infra/terraform.tfvars   # gitignored
make infra-plan
make infra-first-deploy                              # ECR → image push → everything else (~15 min: RDS + CloudFront)
make cloud-seed                                      # prints the demo login codes once
infra/scripts/activate-cost-tag.sh                   # after ~24 h, so the USD 100 budget can filter by tag
```

After that, every push to `main` that passes the `agent` workflow deploys itself (`.github/workflows/deploy.yml`, ADR-0010). `make deploy` still builds, pushes and rolls an image from a laptop. Migrations run on boot (`auto_migrate`, under an advisory lock).

## Web and CD (ADR-0010)

- **Web:** Vercel, not AWS. Root directory `web`, `NEXT_PUBLIC_API_URL` = `terraform output -raw api_url` for Production. Its domain (`https://gtmlab-bice.vercel.app`) is the default in `extra_cors_origins`. Only `main` deploys on Vercel (`web/vercel.json`), so there are no preview origins.
- **CD:** GitHub OIDC provider and role `gtmlab-github-deploy` (`github.tf`), trusted only from `main` of `bernixtersuper/GTMLAB`. Permissions: push to ECR `gtmlab-agent`, register a task definition, update the `gtmlab-agent` service. After `terraform apply`, copy `terraform output deploy_role_arn` to the GitHub Actions variable `AWS_DEPLOY_ROLE_ARN`, and `api_url` to `AGENT_API_URL`.
- **Who owns what:** Terraform owns the task definition shape; CD owns the revision the service runs (`ignore_changes = [task_definition]`). After a Terraform change to the task definition, run `make deploy` or wait for the next CD run.
- **Rollback:** Actions → deploy → Run workflow with `image_tag` set to an earlier tag, or `make rollback TAG=...`.

## Operations

- **Pause the agent (keep forms):** organizer panel kill switch, or `-var llm_backend=fake`.
- **Event night:** stay at `desired_count=1` (login limits and uploads are per task; RUNBOOK-003). If you do change it, use `make deploy ARGS='-var desired_count=N'`. A bare `terraform apply -var ...` resets `image_tag` to `latest`, which doesn't exist in ECR.
- **Logs:** `aws logs tail /gtmlab/agent --follow`.
- **Teardown (20 Dec, T-23):** set `deletion_protection = false` on the DB and apply, then `terraform -chdir=infra destroy`. RDS leaves a final snapshot `gtmlab-final`.

## Shutdown and SSE

`GET /messages/stream` is open for as long as a team tab is. On a deploy or scale-in ECS sends SIGTERM and the agent ends every stream at once (`shutdown.py`); browsers reconnect with backoff to the new task. Three timers, in order:

- ALB `deregistration_delay` **15 s** (`agent.tf`, was 30 s): how long the ALB keeps the old target before dropping it. Streams close on SIGTERM, so a long drain buys nothing.
- uvicorn `--timeout-graceful-shutdown` **10 s** (Dockerfile CMD via `__main__.py`, and `make dev`): after that open connections are cancelled.
- ECS container `stopTimeout` **30 s** (`agent.tf`): SIGKILL after this. It must stay above the graceful timeout.

## Known limits of the demo setup

- CloudFront → ALB is plain HTTP inside the VPC origin (no domain, so no ALB certificate). Viewer traffic is HTTPS.
- DB password and JWT secret live in Terraform state (S3, encrypted, private, versioned).
- Deploy checklist for the owner (Vercel, apply, Bedrock form): [`RUNBOOK-003.md`](RUNBOOK-003.md).

## Models (ADR-0011)

The task gets `GTMLAB_MODEL_FAST` (default `global.anthropic.claude-sonnet-4-6`) and `GTMLAB_MODEL_SMART` (default `global.anthropic.claude-opus-4-6-v1`) from the Terraform variables `model_fast` and `model_smart`. The task role may invoke the 4.x and 5.5 profiles (`var.models`; a precondition fails the plan if a chosen model isn't in that list). 5.5 is not enabled for the account (AWS Sales only), and Bedrock rejects `temperature` (#154), so the adapter never sends it. The in-app spend kill switch is `spend_cap_usd` (USD 150, warning at 80%). If AWS Sales enables 5.5, switch with:

```sh
make deploy ARGS='-var model_fast=global.anthropic.claude-haiku-5-5 -var model_smart=global.anthropic.claude-sonnet-5-5'
```

Any other ID also needs a row in `agent/src/gtmlab_agent/llm/pricing.py`, or the task fails at boot.

## Reset event data (after the rehearsal)

`make cloud-reset CONFIRM=wipe-event-data` snapshots the DB (`gtmlab-pre-reset-*`), truncates the event tables with a one-off ECS task, restarts the service on the same image, reseeds and verifies. No Terraform. It keeps the schema and the personas, clears the spend meter (`llm_call`), and refuses in the account/name checks or on or after the event start (2026-12-18T18:00-03:00) unless `FORCE_DURING_EVENT=1`. Details: [`RUNBOOK-003.md`](RUNBOOK-003.md#reset-after-the-rehearsal).
