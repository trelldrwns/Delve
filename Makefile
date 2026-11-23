SHELL := /bin/bash
COMPOSE := docker compose
API := $(COMPOSE) run --rm api

.PHONY: up down dev logs migrate seed ingest synth jobs eval test lint reset-demo report-figures env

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

migrate:
	$(API) alembic upgrade head

test: ## pytest + front-end typecheck and lint
	cd backend && uv run pytest -q
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run typecheck && npm run lint

lint: test

seed ingest synth jobs eval report-figures:
	@echo "make $@: not built yet (see PROGRESS.md for the phase that adds it)"; exit 1

reset-demo:
	@echo "make reset-demo: not built yet (phase 10)"; exit 1
