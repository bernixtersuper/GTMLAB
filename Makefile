.PHONY: setup dev up down db test lint fmt seed seed-demo web market calibrate dry-run eval infra-init infra-plan infra-first-deploy deploy cloud-seed cloud-organizer-code cloud-snapshot cloud-verify cloud-reset reset-local rollback

setup:         ## one-time: Python and Node dependencies
	cd agent && uv sync
	cd web && npm ci

up:            ## full local stack (Postgres + agent service, fake LLM)
	docker compose up -d --build --wait

down:
	docker compose down

db:            ## just Postgres, for tests and `make dev`
	docker compose up -d --wait db

# make dev CLOCK=2026-12-18T22:05:00-03:00 starts the server clock there (review the night early)
dev: db        ## agent service with reload, against the compose Postgres
	cd agent && $(if $(CLOCK),GTMLAB_CLOCK_START=$(CLOCK) )GTMLAB_ENV=local GTMLAB_JWT_SECRET=local-dev-secret-not-for-prod-0000000 uv run uvicorn gtmlab_agent.app:create_app --factory --reload --port 8000 --timeout-graceful-shutdown 10

test: db       ## never reaches the network or Bedrock (pytest-socket)
	cd agent && uv run pytest

market:        ## generate the synthetic market (spec 003 §2.1) and print its distributions; no DB
	cd agent && uv run python -m gtmlab_agent.engine market --summary

calibrate:     ## run the known ideas through the engine and rank them (spec 003 NFR-04); no DB, not in `make test`
	cd agent && uv run python scripts/calibrate.py

# Scripted dry run of the event night (issue #68): own database gtmlab_dryrun, API on :8199, fake LLM,
# fake event clock. Writes agent/dry-run-report.md. make dry-run ARGS="--keep --seed 7"
# ARGS="--backend bedrock" plays it against the real model with prod settings: spends real USD.
dry-run: db    ## offline: 10 teams play one compressed night through the HTTP API; exits 1 on any failed check
	cd agent && uv run python scripts/dry_run.py $(ARGS)

# On-demand LLM evals (CONTRIBUTING §6). BACKEND=bedrock spends real money: quote the cost first.
# make eval SUITE=voseo BUDGET_USD=0.10 [BACKEND=fake]
BACKEND ?= bedrock
eval: db
	@test -n "$(SUITE)" -a -n "$(BUDGET_USD)" || (echo "usage: make eval SUITE=<name> BUDGET_USD=<usd> [BACKEND=fake]"; exit 2)
	cd agent && GTMLAB_JWT_SECRET=local-dev-secret-not-for-prod-0000000 uv run python -m gtmlab_agent.evals --suite $(SUITE) --budget $(BUDGET_USD) --backend $(BACKEND)

lint:
	cd agent && uv run ruff check . && uv run ruff format --check . && uv run mypy src

fmt:
	cd agent && uv run ruff check --fix . && uv run ruff format .

seed:          ## dev teams and staff codes into the compose database
	docker compose exec -T db psql -U gtmlab -d gtmlab < agent/scripts/seed_dev.sql

# Same wipe as cloud-reset (gtmlab_agent.reset), on the compose DB. It empties your local teams and runs,
# so it needs CONFIRM=wipe-event-data too; LOCAL_DB picks another database (default gtmlab).
LOCAL_DB ?= gtmlab
reset-local: db ## wipe event data of the local DB, keep schema, migrations and personas
	@test "$(CONFIRM)" = "wipe-event-data" || (echo "refused: make reset-local CONFIRM=wipe-event-data [LOCAL_DB=$(LOCAL_DB)]"; exit 2)
	cd agent && GTMLAB_DATABASE_URL=postgresql://gtmlab:gtmlab@localhost:5433/$(LOCAL_DB) uv run python -m gtmlab_agent.reset

seed-demo:     ## scripted demo team DEMO01 (spec 002 FR-28); needs the service running
	cd agent && uv run python scripts/seed_demo_team.py

web:           ## Next.js team app on http://localhost:3000 (spec 002)
	cd web && npm run dev

# --- AWS (ADR-0008: Terraform + AWS CLI). Creating resources costs money: see infra/README.md first.
TF = terraform -chdir=infra

infra-init:    ## one-time: state bucket + terraform init
	infra/scripts/bootstrap-state.sh
	$(TF) init -backend-config=backend.hcl

infra-plan:
	$(TF) plan

infra-first-deploy: ## ECR first, push an image, then everything else
	$(TF) apply -target=aws_ecr_repository.agent
	infra/scripts/deploy.sh

deploy:        ## build + push the agent image and roll the service (ARGS='-var image_tag=... ' passes through; keep desired_count=1)
	infra/scripts/deploy.sh $(ARGS)

cloud-seed:    ## demo teams/staff with random codes (printed once)
	infra/scripts/seed.sh

cloud-organizer-code: ## create or rotate the organizer code (printed once, kept in Secrets Manager)
	infra/scripts/rotate-organizer-code.sh

cloud-snapshot: ## manual RDS snapshot before a deploy with new migrations (rollback point)
	infra/scripts/snapshot.sh $(NAME)

cloud-verify:  ## post-deploy: market loaded + one dry-run launch through the engine (team-ensayo)
	infra/scripts/verify.sh

cloud-reset:   ## after the rehearsal: snapshot, wipe event data, restart, reseed, verify (CONFIRM=wipe-event-data)
	infra/scripts/reset-event-data.sh

rollback:      ## roll the service back: make rollback TAG=<image tag>
	@test -n "$(TAG)" || (echo "usage: make rollback TAG=<image tag>"; exit 2)
	infra/scripts/rollback.sh $(TAG) $(ARGS)
