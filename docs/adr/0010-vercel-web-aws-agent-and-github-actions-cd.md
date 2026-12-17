# Web on Vercel, agent and Postgres on AWS, deploys from GitHub Actions through OIDC

Supersedes the Next.js hosting part of ADR-0006 and ADR-0008 (Amplify) and the USD 100 cap in ADR-0007. On 2026-12-17 the owner decided: AI runs only on AWS Bedrock, the web app moves to Vercel, and AWS credits are no longer a constraint, so the cap is gone. Infrastructure stays minimal. The in-app spend kill switch (`GTMLAB_SPEND_CAP_USD`, ADR-0007) stays as a safety net against a runaway loop, not as a budget.

| Piece | Where |
| --- | --- |
| Web (Next.js) | Vercel, Git integration. Production on `main`, one preview per PR. Root directory `web`. |
| Agent API (FastAPI, LangGraph) | ECS Fargate behind the internal ALB and CloudFront (`infra/agent.tf`, `infra/edge.tf`), sa-east-1 (ADR-0009) |
| Database | RDS Postgres 16 (`infra/data.tf`) |
| Secrets | Secrets Manager |
| Bedrock | The ECS task role. Only `InvokeModel*` on the Haiku 5.5 and Sonnet 5.5 global inference profiles, with the three-part policy from the AWS docs. No keys anywhere. |
| Agent CD | `.github/workflows/deploy.yml`, role `gtmlab-github-deploy` through GitHub OIDC |

The agent stays on AWS because it needs a long-running container (SSE streams, `BackgroundTasks`, migrations and market load at boot, an advisory lock), and because the ECS task role gives it Bedrock access without long-lived credentials.

## How the pieces connect

- **Browser to API:** the web app calls the CloudFront URL directly (`NEXT_PUBLIC_API_URL`, baked in at build time). Next.js never touches the database.
- **CORS:** `settings.cors_origins` (env `GTMLAB_CORS_ORIGINS`, built by Terraform) lists the CloudFront domain plus `extra_cors_origins`, which holds the Vercel production domain. Preview URLs change on every deployment and can't be listed, so the agent has a new `cors_origin_regex` setting (env `GTMLAB_CORS_ORIGIN_REGEX`, Terraform `cors_origin_regex`). It is a full match, anchored on the project's Vercel team slug, and empty by default (previews blocked).
- **Previews call the production API.** There is one API and one database; a second stack would double the cost and the seeding work for a 2-day event. Consequence: a preview build writes to the live database. Acceptable before the event; if a PR needs a destructive test, run it locally against the dev database. The preview environment in Vercel can be pointed at a different URL later without changing anything here.
- **Agent deploy:** push to `main` runs the `agent` workflow (tests, lint, types). When it succeeds, `deploy` assumes the AWS role, builds the ARM64 image on a native ARM runner, pushes it to ECR tagged with the 7-character SHA, registers a new revision of the task definition with that image, points the service at it, waits for the service to be stable and calls `/health` through CloudFront. The ECS circuit breaker (already enabled, `rollback = true`) reverts a revision whose tasks fail the ALB health check, and the workflow then fails. Web-only pushes don't deploy the agent. `config/**` now triggers `agent` too, because the image bundles it.
- **Terraform and CD split ownership.** Terraform owns the shape of the task definition (env, secrets, roles). CD owns which revision the service runs, so the service has `ignore_changes = [task_definition]`. CD always copies the latest revision of the family and swaps the image. After a `terraform apply` that changes the task definition, `make deploy` (or the next CD run) activates it. Terraform is still applied by hand by the owner; CD gets no Terraform, state or IAM permissions.

## GitHub OIDC trust and deploy role

- Provider `token.actions.githubusercontent.com`, audience `sts.amazonaws.com`. No thumbprint is set: AWS validates GitHub's certificate against its trusted CA library, and the AWS provider treats the list as optional. An account can hold only one provider per URL; `create_github_oidc_provider = false` reuses an existing one (for example from `crave`).
- Trust: `sub` equals `repo:bernixtersuper/GTMLAB:ref:refs/heads/main`. Pull requests and forks can't assume the role. A manual `workflow_dispatch` run on `main` can, and is the rollback path.
- Permissions: ECR login; push and read on the `gtmlab-agent` repository; `ecs:RegisterTaskDefinition` and `ecs:DescribeTaskDefinition` (no resource-level support); `ecs:UpdateService` and `ecs:DescribeServices` on the `gtmlab-agent` service only; `iam:PassRole` on the two gtmlab ECS roles, only to `ecs-tasks.amazonaws.com`.
- Everything is named `gtmlab*` and tagged `project=gtmlab`. The `crave` project shares the account and nothing here reads or changes it.

## Bedrock model access (#66)

Access is a per-account step, not Terraform: submit Anthropic's use case form in the Bedrock console for sa-east-1 and make sure Haiku 5.5 and Sonnet 5.5 are available. It is checked in three places, none of which spends meaningful money:

1. `aws bedrock get-use-case-for-model-access --region sa-east-1` returns the submitted form instead of "You have not filled out the request form".
2. `cd agent && uv run python scripts/bedrock_smoke.py` makes one cheap call per model from the owner's credentials (< USD 0.01).
3. After the first deploy with `llm_backend=bedrock`, one coach turn in the app, then `aws logs tail /gtmlab/agent` shows no `AccessDeniedException`. This is the only check that exercises the task role itself.

Until all three pass the stack runs with `llm_backend=fake`, as today.

## Considered options

- **Supabase for the database:** not chosen. RDS is in the same region and VPC as the agent (no extra account, no cross-provider hop, no public database endpoint, the existing Terraform and snapshots keep working), and moving would only save the RDS line item, which credits cover.
- **Agent on Vercel functions:** rejected. Long SSE streams, background tasks and boot-time migrations don't fit serverless functions.
- **Agent on Amplify or App Runner:** no benefit over the working ECS stack.
- **Terraform in CD:** rejected for now. It would need broad IAM and state access in GitHub. The owner applies infrastructure; CD only swaps images.
- **Long-lived AWS keys in GitHub secrets:** rejected in favor of OIDC.

## Consequences

- `infra/amplify.tf` and the `web_*` variables are removed. Nothing was ever created from them (`aws amplify list-apps` was empty).
- Vercel runs in its own account and region. Page loads add a hop from Vercel's edge to the browser, and API calls still go browser to CloudFront in sa-east-1, so the API latency from Buenos Aires is unchanged.
- Rollback of the agent is `workflow_dispatch` on `deploy` with an old `image_tag`, or `make rollback TAG=...`. Rollback of the web is "Promote to Production" on a previous Vercel deployment. Migrations are additive and stay applied.
- The deploy role can run any image in `gtmlab-agent` with the existing task roles. Anyone who can push to `main` can therefore change what runs in the account's agent task. Branch protection on `main` is the control for that.
