# Delve

The Chanakya University research commons. Members connect with each other, discuss ideas in the Commons, build a shared library, and search any research topic in one place: papers, the Chanakya library, people and posts, in four panels. An assistant, Ask Delve, answers questions from the library with citations.

Data Mining and Warehousing, V Semester B.Tech, summative mini-project (28-11-2026). The full write-up is in [docs/report/report.md](docs/report/report.md).

---

## Contents

1. [Requirements](#requirements)
2. [Setup](#setup)
3. [Demo accounts](#demo-accounts)
4. [Architecture](#architecture)
5. [Reproduce every result](#reproduce-every-result)
6. [Commands](#commands)
7. [Troubleshooting](#troubleshooting)
8. [Development](#development)

---

## Requirements

- Docker with Compose v2, and about 8 GB of free disk space (images, the embedding model and the database)
- 8 GB RAM minimum; 16 GB if you also run the local LLM
- For development and tests only: Node 20+ with npm, and [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 itself)

No API key is needed. The seed corpus is committed, and the assistant falls back to a local model or an extractive mode.

---

## Setup

### 1. Configure

```bash
cp .env.example .env
```

`make up` does this for you if `.env` is missing. Then edit `.env`:

| Variable | Needed? | What to put there |
|---|---|---|
| `SEED_PASSWORD` | Yes | The password for every demo account. Pick any value. |
| `SECRET_KEY` | Outside `APP_ENV=dev` | Output of `openssl rand -hex 32`. The API refuses to start with `change-me` unless `APP_ENV=dev`. |
| `GEMINI_API_KEY` | Optional | Free key from [Google AI Studio](https://aistudio.google.com) → Get API key. Without it, Ask Delve uses the local model, then the extractive mode. |
| `GEMINI_MODEL` | With a Gemini key | `gemini-3.1-flash-lite` (the model the evaluation used) |
| `OLLAMA_MODEL` | Optional | `llama3.2:3b`. Use `llama3.2:1b` on an 8 GB machine. |
| `OPENALEX_API_KEY`, `CONTACT_EMAIL` | Only for a live pull | Free key at openalex.org → Settings → API. The email goes in the User-Agent of API calls. |
| `SEMANTIC_SCHOLAR_API_KEY` | Optional | Without it, live enrichment shares a slow public pool. |

Never commit `.env`. It is gitignored, and the pre-commit hook blocks it.

Host ports are set in `.env` too (`DB_HOST_PORT`, `API_HOST_PORT`, `MINIO_HOST_PORT`, `WEB_HOST_PORT`). Change them if something else on your machine uses them.

### 2. Start and load the demo

```bash
make up            # build and start db, minio, api, worker, web; waits until healthy
make reset-demo    # DESTRUCTIVE: wipes the database, then loads the corpus and the synthetic university
```

`make reset-demo` takes about 5 minutes on a laptop. It runs `migrate`, `seed` (from the committed snapshot, offline), `synth` (seed 42) and `jobs` (embeddings, dedup, author linking, spam, PageRank, recommendations, trends, warehouse), then restarts the API and worker.

Open:

- App: <http://localhost:8080>
- API health: <http://localhost:8010/api/health>
- MinIO console: <http://localhost:9011> (user `MINIO_ACCESS_KEY`, password `MINIO_SECRET_KEY` from `.env`)

### 3. Optional: the local LLM

```bash
docker compose --profile local-llm up -d ollama
docker compose exec ollama ollama pull llama3.2:3b
```

On CPU the first answer takes about 20–30 seconds while the model loads.

---

## Demo accounts

Every demo account uses the password in `SEED_PASSWORD`.

| Email | Role | Use it to show |
|---|---|---|
| `admin@delve.example.org` | admin | Admin dashboard (Settings → Admin dashboard): overview, drill-down, collaboration map, trends and alerts, moderation queue, pipeline, evaluation |
| `faculty@delve.example.org` | faculty (Engineering) | A busy faculty profile with linked corpus authors |
| `student@delve.example.org` | student (Engineering, 65 saves) | Home "For you", the Library "For you" rail, "also saved" on a paper, People you may know |
| `newstudent@delve.example.org` | student, no history | Cold start: lands on onboarding; pick a school and topics, then see the recommendations change |

More accounts, including the planted spam accounts, are listed in [docs/demo-accounts.md](docs/demo-accounts.md). Any other synthetic member signs in as `<handle>@delve.example.org`.

Add `/?demo=1` to the URL once to show "Why this result?" score breakdowns in search (`/?demo=0` hides them).

---

## Architecture

```mermaid
flowchart LR
  PWA["React PWA"] --> WEB["web: nginx"] --> API["api: FastAPI"]
  API --> PG[("Postgres + pgvector")]
  API --> GOLD[("DuckDB gold")]
  API --> LLM{"Gemini → Ollama → extractive"}
  WORKER["worker: nightly jobs"] --> SRC["OpenAlex · arXiv · S2 · RSS"]
  WORKER --> BRONZE[("MinIO bronze")] --> SILVER[("MinIO silver")] --> PG
  SILVER --> GOLD
```

| Path | What lives there |
|---|---|
| `backend/delve/` | FastAPI app (`api/`), ingestion (`ingest/`), search (`search/`), dedup and author linking (`dedup/`), PageRank (`graph/`), recommendations (`recs/`), trends (`trends/`), spam (`spam/`), assistant (`rag/`), warehouse (`warehouse/`), synthetic data (`synth/`), evaluation runners (`eval/`), nightly jobs (`jobs/`), tests (`tests/`) |
| `frontend/src/` | React app: feature folders (`features/`), shared components, design tokens (`design/`) |
| `config/` | Schools and topics, source budgets, RSS feeds |
| `data/snapshots/seed_corpus/` | The committed seed corpus (raw bronze responses + checksums) |
| `ground_truth/` | Planted duplicates, author variants, spam accounts and spikes (written by `make synth`) |
| `eval/datasets/`, `eval/results/` | Evaluation questions and queries; results, summary tables and figures |
| `docs/report/` | Report, libraries and models, figures |

Section 2 of the report has the full architecture, data design and method descriptions.

---

## Reproduce every result

```bash
make up
make reset-demo   # clean database: snapshot corpus + synthetic university (seed 42) + jobs
make eval         # every evaluation runner
```

`make eval` writes:

- `eval/results/<component>.json`: full results, each with git SHA, corpus hash, seed and timestamp
- `eval/results/summary.md` and `summary.json`: the headline tables that the report quotes
- `eval/results/figures/*.png`: the report's evaluation figures

Run one or a few runners with `make eval EVAL="search dedup"`. The runners are `search`, `dedup`, `authors`, `graph`, `recs`, `spikes` (also writes `sketches`), `spam`, `rag`, `topics` and `ingest`.

Expected values (from the submitted run):

| Check | Value |
|---|---|
| Corpus hash after `make seed` | `9cdeefcd13d107c7…2c2a` (`make corpus` prints it) |
| `ground_truth/*.csv` after `make synth` | byte-identical to the committed files (`git status` stays clean) |
| Every number in `eval/results/summary.md` | identical, except latencies and the RAG generation scores (see below) |

**What can differ:**

- **Latencies** depend on the machine.
- **RAG generation** (`EVAL=rag`) calls Gemini and Ollama. Gemini answers are not guaranteed to be identical between calls, and without `GEMINI_API_KEY` the Gemini rows are skipped. Every answer is cached in `llm_cache`, so a second `make eval` on the same database reuses the cached answers. A `reset-demo` empties the cache.
- **The Gemini free tier** sometimes answers 503 "high demand". Re-run `make eval EVAL=rag`: answers that already succeeded come from the cache.
- **The ingestion runner** builds a scratch `delve_eval` database and `eval-bronze`/`eval-silver` buckets, and drops them afterwards. It never touches the demo data.

Faithfulness grades for RAG are in `eval/datasets/rag_faithfulness.csv`. A grade is kept only while its answer is unchanged, so after a `reset-demo` (which empties `llm_cache`) the Gemini rows may come back ungraded. The search queries and RAG questions, and how they were made, are described in `eval/datasets/README.md`.

---

## Commands

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop the stack |
| `make reset-demo` | **Destructive.** Wipe the database, then migrate, seed, synth, jobs |
| `make migrate` | Alembic migrations + schools and topics |
| `make seed` | Load the seed corpus from the committed snapshot (offline). `SOURCE=live` pulls from the APIs (needs keys) |
| `make ingest` | Incremental refresh from the live sources (only new or changed records) |
| `make snapshot` | Write bronze to `data/snapshots/seed_corpus/` after a live pull |
| `make corpus` | Corpus counts, citation edges and the corpus hash |
| `make synth` | Synthetic university + `ground_truth/` + sanity figures (`SEED=42`). Run `make jobs` after it |
| `make jobs` | The nightly chain by hand (`JOBS="recs trends"` for some) |
| `make eval` | Every evaluation runner (`EVAL="search"` for one) |
| `make test` | pytest (real Postgres and MinIO), ruff, TypeScript typecheck, ESLint, Prettier |
| `make dev` | Back end in Docker, front end via Vite with hot reload on `:5173`, reachable on your LAN |
| `make logs` | Follow service logs |
| `make api-types` | Regenerate the front-end API types from the OpenAPI schema |

---

## Troubleshooting

**A port is already in use.** Change `DB_HOST_PORT`, `API_HOST_PORT`, `MINIO_HOST_PORT`, `MINIO_CONSOLE_HOST_PORT` or `WEB_HOST_PORT` in `.env`, then `make up`.

**`make up` fails on the API healthcheck with a `SECRET_KEY` error.** Set `APP_ENV=dev`, or set `SECRET_KEY` to the output of `openssl rand -hex 32`.

**Ollama on a Mac.** Docker on macOS cannot use the Apple GPU, so Ollama in a container runs on CPU only and is slow. Run Ollama natively instead:

1. Install it from <https://ollama.com/download> (or `brew install ollama`) and start it.
2. Run `ollama pull llama3.2:3b`.
3. In `.env`, set `OLLAMA_BASE_URL=http://host.docker.internal:11434`.
4. Run `make up`.

Do not start the `local-llm` profile in that case.

**Ollama is slow or runs out of memory.** Set `OLLAMA_MODEL=llama3.2:1b` and pull that model. The first call after a restart loads the model, which takes longer.

**Ask Delve always answers from the local model or in extractive mode.** Check the footer under the answer: it names the provider and model. Then check:

- `GEMINI_API_KEY` is set and `LLM_OFFLINE` is `false`.
- `GEMINI_MODEL` is a current model ID. Retired IDs return 404, and the app falls back silently.
- The free tier allows only a few requests per minute and per day. A 429 or 503 falls back on purpose.

Run `make logs` and look for `delve.rag` lines.

**API keys for a live pull.**

- OpenAlex has required a key since February 2026. Without it the OpenAlex step is skipped with a warning.
- A Semantic Scholar key that returns 403 can be left empty; keyless requests work, only slower.
- arXiv answers 429 often. The connector waits and skips a category that keeps failing, and retries it the next night.

**The admin dashboard says the warehouse is not built (503).** Run `make jobs JOBS=warehouse`.

**Search or recommendations look stale after `make synth`.** Run `make jobs`. Synth leaves the member vectors and recommendation caches empty.

**`make test` fails to connect to the database.** It starts `db` and `minio` itself, but needs the host ports from `.env` (default `5433` and `9010`). Tests use a separate `delve_test` database and `test-*` buckets.

**Start completely fresh.** `make down`, then `docker volume rm delve_pgdata delve_miniodata` (this deletes all data; `delve_models` keeps the downloaded embedding model), then `make up && make reset-demo`.

---

## Development

```bash
make dev    # back end in Docker; Vite with hot reload on :5173
```

To test on a phone, open `http://<your-laptop-LAN-IP>:5173` on a phone on the same Wi-Fi.

Pre-commit hooks block `.env` files and obvious secrets, and run ruff, ESLint and Prettier:

```bash
uv tool install pre-commit
pre-commit install
```

Project rules for contributors (and for Claude Code) are in `CLAUDE.md`. Build progress and every technical decision are logged in `PROGRESS.md`.
