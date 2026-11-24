SHELL := /bin/bash
COMPOSE := docker compose
API := $(COMPOSE) run --rm api

.PHONY: api-types up down dev logs migrate seed ingest snapshot corpus synth jobs eval test lint reset-demo report-figures env
SOURCE ?= snapshot
SEED ?= 42

env:
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example")

up: env ## start the full stack
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

dev: env ## back end in docker, front end via Vite (HMR, reachable on your LAN for phone testing)
	$(COMPOSE) up -d --build --wait db minio minio-init api worker
	cd frontend && npm install && npm run dev -- --host

logs:
	$(COMPOSE) logs -f --tail=100

migrate: ## schema + reference data (schools, topics)
	$(API) sh -c 'alembic upgrade head && python -m delve.db.reference'

test: ## pytest (needs the db container) + front-end typecheck and lint
	$(COMPOSE) up -d --wait db minio
	cd backend && uv run pytest -q
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run typecheck && npm run lint

lint: test

api-types: ## regenerate front-end API types from FastAPI's OpenAPI schema
	cd backend && uv run python -c 'import json; from delve.main import app; print(json.dumps(app.openapi()))' > ../frontend/src/api/openapi.json
	cd frontend && npx -y openapi-typescript@7.13.0 src/api/openapi.json -o src/api/schema.d.ts

seed: ## load the seed corpus: SOURCE=snapshot (default, offline) or SOURCE=live (needs API keys)
	$(API) python -m delve.ingest seed --source $(SOURCE)

ingest: ## incremental refresh from live sources (only new or changed records)
	$(API) python -m delve.ingest incremental

snapshot: ## write bronze to data/snapshots/seed_corpus (after a live pull)
	$(API) python -m delve.ingest snapshot

corpus: ## corpus counts, citation edges and corpus hash
	$(API) python -m delve.ingest stats

synth: ## synthetic university + ground_truth/ + docs/report/figures/synth_*.png (SEED=42)
	$(API) sh -c 'alembic upgrade head && python -m delve.synth --seed $(SEED)'

jobs: ## downstream jobs: embeddings, dedup, authors, spam, PageRank, recs, trends (JOBS="trends" for one)
	$(API) python -m delve.jobs $(JOBS)

eval: ## every evaluation runner -> eval/results/*.json, summary.md/json, figures (EVAL="search" for one)
	$(COMPOSE) run --rm -e GIT_SHA=$$(git rev-parse --short HEAD) api python -m delve.eval $(EVAL)

report-figures: eval ## figures are written by the evaluation runners (eval/results/figures) and make synth (docs/report/figures)

reset-demo: env ## DESTRUCTIVE: wipe the database, then migrate, seed (snapshot), synth, jobs
	$(COMPOSE) up -d --wait db minio  # minio-init runs via api's depends_on; --wait fails on a named one-shot
	$(COMPOSE) exec -T db sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"'
	$(MAKE) migrate
	# silver is derived; stale objects from earlier live pulls would leak into the replay
	$(API) python -c 'from delve.core.settings import get_settings as s; from delve.ingest.bronze import get_store; get_store().remove_all(s().silver_bucket)'
	$(MAKE) seed SOURCE=snapshot
	$(MAKE) synth
	$(MAKE) jobs
	# the API caches search indexes and the warehouse connection in process
	$(COMPOSE) restart api worker
	$(COMPOSE) up -d --wait
