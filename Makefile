.PHONY: dev up down db test lint fmt seed eval

up:            ## full local stack (Postgres + agent service, fake LLM)
	docker compose up -d --build --wait

down:
	docker compose down

db:            ## just Postgres, for tests and `make dev`
	docker compose up -d --wait db

dev: db        ## agent service with reload, against the compose Postgres
	cd agent && GTMLAB_JWT_SECRET=local-dev-secret-not-for-prod-0000000 uv run uvicorn gtmlab_agent.app:create_app --factory --reload --port 8000

test: db       ## never reaches the network or Bedrock (pytest-socket)
	cd agent && uv run pytest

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
