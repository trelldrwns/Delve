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
| pyarrow | Silver layer: explicit Parquet schemas for works, authorships, references, articles | Typed columnar files that DuckDB reads directly for the gold layer; also the member-activity silver export (phase 9) |
| feedparser | Parses arXiv Atom responses and the curated RSS/Atom feeds | Handles RSS 0.9x/1.0/2.0 and Atom quirks; arXiv's own API docs recommend it |
| sentence-transformers | Embeddings service: batch-encodes paper text and RAG chunks on the CPU | Standard wrapper for the model below; normalised vectors make cosine a dot product |
| `all-MiniLM-L6-v2` (model) | 384-d text embeddings for papers, chunks, posts, topics and member interests | Small (≈90 MB), fast on a laptop CPU, good quality for semantic search; locked in MAIN_PROMPT §2 |
| PyTorch (CPU wheel) | Runtime for the embedding model | The CPU-only wheel from download.pytorch.org avoids ~3 GB of CUDA libraries in the image |
| NumPy | Topic assignment (paper vs topic-name cosine matrix); daily topic arrays, weekday deseasonalisation, z-score/EWMA spike detection, the Count-Min Sketch table | The array library every ML package here already depends on; now a direct dependency |
| Matplotlib | Report figures: synthetic-data sanity plots (`docs/report/figures/synth_*.png`), evaluation curves later | Standard static plotting for PNG figures in a written report; headless `Agg` backend |
| bm25s + PyStemmer | BM25 (Lucene variant) indexes for the Papers, Library, People and Posts panels, with English stopwords and Snowball stemming | Pure-Python/NumPy, indexes 2.7k papers in well under a second, so the API keeps the indexes in memory and rebuilds them when rows change; no search server needed |
| datasketch | MinHash (128 permutations) and LSH for near-duplicate papers and for the spam near-duplicate-rate feature; HyperLogLog for distinct members per topic (stream-sketch evaluation) | The standard MinHash/LSH implementation; picks bands × rows for a target Jaccard (14 × 9 for 0.7). Its HyperLogLog is the textbook algorithm with bias correction. The Count-Min Sketch is our own (`trends/sketches.py`, ~40 lines, stdlib BLAKE2b hashing) because the spec asks for it to be implemented and tested |
| rapidfuzz | Jaro-Winkler similarity between author names (entity resolution) | Fast C++ string metrics with a small API; MIT licence |
| NetworkX | PageRank on the citation and member graphs; Louvain communities; seeded spring layout for the admin community map | Graphs here are small (2.7k / 121 nodes), so a pure-Python library is fast enough and easy to explain |
| scikit-learn | Logistic regression for author matching (evaluation); Isolation Forest spam scores (300 trees, fixed seed); ROC-AUC, PR-AUC and PR curves in the spam evaluation; silhouette and adjusted Rand index for the topic clusters | The reference implementation of both; already a dependency of the stack |
| SciPy | Average-rank percentiles for PageRank scores (`rankdata`); sparse member × paper save matrix for item-item recommendations; Ward linkage, tree cuts and dendrogram coordinates for the topic clusters | Comes with scikit-learn; ties handled correctly |
| mlxtend | FP-Growth frequent itemsets and association rules (support, confidence, lift) on save baskets | The standard Python FP-Growth implementation taught in the course; returns every rule metric the report needs |
| pandas | One-hot basket table that mlxtend's `fpgrowth` takes as input | Required by mlxtend; not used elsewhere |
| google-genai | Ask Delve's default provider: streams Gemini Flash answers (`generate_content_stream`, thinking level low, temperature 0, SDK retries off so a failure falls back at once) | Google's current official SDK for the Gemini API (replaces `google-generativeai`); the spec names it. Ollama is called over its plain HTTP API with httpx instead of another client library |
| DuckDB | Gold layer: builds the star schema (`data/warehouse/delve.duckdb` + Parquet) by reading silver Parquet straight from MinIO through the `httpfs` extension; the admin API queries it read-only | Locked stack. In-process columnar SQL over Parquet: no extra server, millisecond aggregates on this data. `httpfs` is installed into the Docker image at build time so runs stay offline; a local mirror is the fallback |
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
| Recharts | Admin dashboard charts (lines, bars, areas), themed with the design tokens | Locked stack; declarative React charts. Lazy-loaded with the admin chunk so members never download it. The heatmaps, dendrogram and community map are plain SVG/HTML |
| ESLint + typescript-eslint + react-hooks, Prettier | Lint and format | Enforces strict TS, hook rules and a no-raw-hex rule for components |

## Services (Docker images)

| Image | What it does here | Why this one |
|---|---|---|
| `pgvector/pgvector:pg17` | Postgres 17 with the pgvector extension | One database for relational data and HNSW vector search |
| `cgr.dev/chainguard/minio` | S3-compatible object storage for bronze/silver | MinIO no longer publishes Docker Hub images; Chainguard builds it from source. Pinned by digest. |
| `nginx:stable-alpine` | Serves the built SPA and proxies `/api` | Small, standard static server; SSE-friendly proxying |
| `ollama/ollama` (optional profile) | Local LLM fallback for the research assistant | Keeps F8 working with no hosted key and no internet |

## Language models

| Model | What it does here | Why this one |
|---|---|---|
| `gemini-3.1-flash-lite` (Google, hosted) | Ask Delve's first provider: answers from the 6 retrieved passages with `[n]` citations, streamed | Free tier, first token in about 5 s. `gemini-3.8-flash` was tried first, but its free tier allows 20 requests a day and often answered 503 "high demand" |
| `llama3.2:3b` (Meta, via Ollama) | Local fallback when Gemini fails or there is no key or internet | Fits in about 3 GB of RAM and runs on a laptop CPU; follows the citation format well enough. `llama3.2:1b` is the documented choice for 8 GB machines |

## Development tools (not project dependencies)

| Tool | What it does here | Why this one |
|---|---|---|
| Playwright + axe-core (`axe-playwright-python`) | Accessibility sweep: 17 pages × light and dark themes, 0 violations; screenshots during development | Runs the real browser against the real app. Called with `uv run --no-project --with …`, so it never enters the app's dependencies |
