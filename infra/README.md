# infra: GTM Lab on AWS (Terraform + AWS CLI, ADR-0008)

Everything for spec 001 design §8 in **us-east-1**, tagged `project=gtmlab`. The account also runs another project (`crave`); nothing here references or changes its resources, and every name starts with `gtmlab`.

```
browser ──HTTPS──▶ CloudFront (*.cloudfront.net) ──VPC origin──▶ internal ALB (private subnets, idle 300 s)
                                                                    │
                                     Fargate ARM64 task (public subnet, public IP for egress, no NAT)
                                       ├──▶ RDS Postgres 16 db.t4g.micro (private subnets, not public)
                                       └──▶ Bedrock mantle (task role: CreateInference on Haiku/Sonnet 5.5 only)
```

## Cost (us-east-1 on-demand, quoted before creation per CLAUDE.md)

| Item | USD / month | USD / day |
| --- | --- | --- |
| ALB (internal, low LCU) | ~17 | 0.56 |
| RDS db.t4g.micro + 20 GB gp3, 7-day PITR | ~14 | 0.46 |
| Fargate 0.25 vCPU / 1 GB ARM64, 1 task | ~8.5 | 0.28 |
| Public IPv4 for the task | ~3.6 | 0.12 |
| Secrets Manager (2 secrets) | 0.80 | 0.03 |
| CloudWatch Logs, ECR, S3 state, CloudFront (free tier), Budgets | < 1 | < 0.03 |
| **Infrastructure total** | **~45** | **~1.50** |
| Bedrock (demo use, Haiku; spend-capped in app at USD 20) | usage | ~0.01 per coach turn |

Running from now to teardown on 20 Dec is about **USD 30** of infrastructure, within ADR-0007's ~USD 40. `desired_count=0` saves ~USD 0.40/day when idle; ALB and RDS keep billing until deleted.

## First deploy

```sh
make infra-init                                      # state bucket (S3) + terraform init
echo 'budget_email = "you@example.com"' > infra/terraform.tfvars   # gitignored
make infra-plan
make infra-first-deploy                              # ECR → image push → everything else (~15 min: RDS + CloudFront)
make cloud-seed                                      # prints the demo login codes once
infra/scripts/activate-cost-tag.sh                   # after ~24 h, so the USD 100 budget can filter by tag
```

After that, `make deploy` builds, pushes and rolls a new image. Migrations run on boot (`auto_migrate`, under an advisory lock).

## Operations

- **Pause the agent (keep forms):** organizer panel kill switch, or `-var llm_backend=fake`.
- **Event night:** `terraform apply -var desired_count=2 -var spend_cap_usd=25`.
- **Logs:** `aws logs tail /gtmlab/agent --follow`.
- **Teardown (20 Dec, T-23):** set `deletion_protection = false` on the DB and apply, then `terraform -chdir=infra destroy`. RDS leaves a final snapshot `gtmlab-final`.

## Known limits of the demo setup

- CloudFront → ALB is plain HTTP inside the VPC origin (no domain, so no ALB certificate). Viewer traffic is HTTPS.
- DB password and JWT secret live in Terraform state (S3, encrypted, private, versioned).
- No web front end yet: the API (and FastAPI's `/docs`) is what's served.
