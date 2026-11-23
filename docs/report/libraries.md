# Libraries and models

Every library, service image and pretrained model used by Delve: what it does in the design, and why it was chosen.

## Back end (Python 3.12, managed with uv)

| Library | What it does here | Why this one |
|---|---|---|
| FastAPI | HTTP API, request validation, generated OpenAPI schema | Typed, async-capable, and its OpenAPI output drives the front-end types |
| Uvicorn | ASGI server for the API | Standard FastAPI server, small and fast |
| Pydantic v2 / pydantic-settings | Request/response schemas; settings loaded from env | Validation at the trust boundary; config only via env (no secrets in code) |
| SQLAlchemy 2 | ORM and query layer for Postgres | Mature, typed 2.0 API, works with Alembic |
| Alembic | Schema migrations | The standard migration tool for SQLAlchemy; reproducible schema from empty |
| psycopg 3 | Postgres driver | Current-generation driver; binary wheels need no system libs |
| pgvector (Python) | SQLAlchemy `Vector(384)` column type for embeddings | Official pgvector binding; HNSW indexes declared in the models |
| argon2-cffi | Password hashing (argon2id) | Current OWASP-recommended password hash; memory-hard |
| PyJWT | Signed access (15 min) and refresh (14 days) tokens in httpOnly cookies | Small, standard JWT library; HS256 with the server secret |
| PyYAML | Reads `config/*.yaml` (schools, topics, feeds) | Config files stay human-editable |
| APScheduler 3 | Runs the nightly job chain in the `worker` service | In-process cron without extra infrastructure (no Celery/Redis needed) |
| httpx | HTTP client for every ingestion connector; `MockTransport` replays recorded fixtures in tests | Sync + async API, timeouts, a mock transport, and it already backs FastAPI's TestClient |
| tenacity | Retries for connector requests: exponential backoff with jitter on 429/5xx and network errors | Declarative retry policy instead of hand-rolled loops; jitter avoids synchronised retries |
| minio (Python SDK) | Writes and reads bronze (raw responses) and silver (Parquet) objects in MinIO | Official, small S3 client for MinIO; lighter than boto3 for the four calls we need |
| pyarrow | Silver layer: explicit Parquet schemas for works, authorships, references, articles | Typed columnar files that DuckDB reads directly for the gold layer (phase 9) |
| feedparser | Parses arXiv Atom responses and the curated RSS/Atom feeds | Handles RSS 0.9x/1.0/2.0 and Atom quirks; arXiv's own API docs recommend it |
| sentence-transformers | Embeddings service: batch-encodes paper text and RAG chunks on the CPU | Standard wrapper for the model below; normalised vectors make cosine a dot product |
| `all-MiniLM-L6-v2` (model) | 384-d text embeddings for papers, chunks, posts, topics and member interests | Small (≈90 MB), fast on a laptop CPU, good quality for semantic search; locked in MAIN_PROMPT §2 |
| PyTorch (CPU wheel) | Runtime for the embedding model | The CPU-only wheel from download.pytorch.org avoids ~3 GB of CUDA libraries in the image |
| NumPy | Topic assignment (paper vs topic-name cosine matrix); numeric work in later phases | The array library every ML package here already depends on; now a direct dependency |
| Matplotlib | Report figures: synthetic-data sanity plots (`docs/report/figures/synth_*.png`), evaluation curves later | Standard static plotting for PNG figures in a written report; headless `Agg` backend |
| pytest | Tests | Standard Python test stack |
| ruff | Lint and format | One fast tool replaces flake8, isort and black |

## Front end (TypeScript, React)

| Library | What it does here | Why this one |
|---|---|---|
| React 19 | UI | Locked stack; SPA gives app-like transitions |
| Vite | Dev server (HMR) and production build | Fast builds; first-class React + Tailwind plugins |
| TypeScript (strict) | Static types for all front-end code | Catches API and prop mismatches before runtime |
| React Router | Client routing, route error boundaries | Locked stack; data-router API with nested layouts (AppShell) |
| TanStack Query | Server state: caching, refetch, optimistic updates | Locked stack; keeps server state out of component state |
| openapi-fetch + openapi-typescript | Typed API client generated from FastAPI's OpenAPI (`make api-types`) | Front-end types never drift from the API. The generator runs via pinned `npx` because it peer-requires TypeScript 5 |
| react-markdown | Renders member posts and replies written in Markdown | Safe by default: raw HTML in a post is escaped (`skipHtml`), nothing goes through `dangerouslySetInnerHTML`, so no separate sanitiser is needed |
| Tailwind CSS v4 | Styling; utilities mapped onto the design tokens | Tokens stay in CSS variables, so restyling never touches components |
| Motion (motion.dev) | Layout animations: dock-to-search morph, sliding indicators, presence | Layout and shared-element animation with springs; respects reduced motion |
| lucide-react | Icon set | Consistent 1.75 stroke icons, tree-shakeable |
| vite-plugin-pwa | Web app manifest and service worker | Installable PWA and offline shell with little config |
| @fontsource-variable (Geist, Geist Mono, Newsreader) | Self-hosted fonts | App must run offline: no runtime Google Fonts |
| ESLint + typescript-eslint + react-hooks, Prettier | Lint and format | Enforces strict TS, hook rules and a no-raw-hex rule for components |

## Services (Docker images)

| Image | What it does here | Why this one |
|---|---|---|
| `pgvector/pgvector:pg17` | Postgres 17 with the pgvector extension | One database for relational data and HNSW vector search |
| `cgr.dev/chainguard/minio` | S3-compatible object storage for bronze/silver | MinIO no longer publishes Docker Hub images; Chainguard builds it from source. Pinned by digest. |
| `nginx:stable-alpine` | Serves the built SPA and proxies `/api` | Small, standard static server; SSE-friendly proxying |
| `ollama/ollama` (optional profile) | Local LLM fallback for the research assistant | Keeps F8 working with no hosted key and no internet |
