# Delve

The Chanakya University research commons: connect with members, discuss ideas in the Commons, build a shared library, and search any research topic in one place.

> Work in progress. Full setup, architecture, demo accounts and evaluation reproduction steps arrive in phase 11. See `PROGRESS.md` for the current state.

## Requirements

- Docker with Compose v2
- Node 20+ and npm (front-end dev and tests)
- [uv](https://docs.astral.sh/uv/) (back-end tests; it installs Python 3.12 itself)

## Quick start

```bash
cp .env.example .env      # make up does this for you if .env is missing
make up                   # builds and starts db, minio, api, worker, web; waits until healthy
```

- App: http://localhost:8080
- API health: http://localhost:8010/api/health
- MinIO console: http://localhost:9011

Host ports are set in `.env` (`DB_HOST_PORT`, `API_HOST_PORT`, ...) so they can avoid anything else on your machine.

## Front-end development

```bash
make dev    # back end in Docker, Vite with HMR on :5173, exposed on your LAN
```

To test on a phone, open `http://<your-laptop-LAN-IP>:5173` on a phone on the same Wi-Fi.

## Commands

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop the stack |
| `make dev` | Back end in Docker, front end via Vite |
| `make migrate` | Run Alembic migrations |
| `make seed` | Load the seed corpus from the committed snapshot (offline) |
| `make synth` | Generate the synthetic university and `ground_truth/` (deterministic, `SEED=42`) |
| `make test` | pytest, ruff, TypeScript typecheck, ESLint and Prettier |
| `make logs` | Follow service logs |

## Demo accounts

Created by `make synth`. Every synthetic account uses the password in `SEED_PASSWORD` (`.env`).

| Email | Role | Use it to show |
|---|---|---|
| `admin@delve.example.org` | admin | admin dashboard, moderation queue |
| `faculty@delve.example.org` | faculty | a busy faculty profile, linked corpus authors |
| `student@delve.example.org` | student | a student with six months of history |
| `newstudent@delve.example.org` | student | cold start: no history, onboarding not done |

## Pre-commit hooks

```bash
uv tool install pre-commit
pre-commit install
```

The hooks block `.env` files and obvious secrets, and run ruff, ESLint and Prettier.
