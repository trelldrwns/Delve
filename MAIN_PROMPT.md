# Delve: Main Build Prompt and Phase-wise Implementation Plan

> You (Claude Code) are building **Delve**, a research commons for Chanakya University, Bengaluru. This file is the source of truth for *what* to build and *in what order*. `DESIGN.md` is the source of truth for *how it looks and moves*. `PROGRESS.md` is where you track state. Read all three before starting any phase.

---

## 0. Context

- **Course:** Data Mining and Warehousing, V Semester B.Tech, Summative Mini-Project.
- **Brief:** "Chanakya Research Commons". The team may choose its own app name, and it is **Delve**.
- **Team:** one developer (the user), working with you.
- **Hard deadline:** submission **28-11-2026**. Every phase has a target day. If a phase overruns, use the cut list in §13. Do not silently drop scope.
- **Marking (from the brief):**

  | Component | Weight |
  |---|---|
  | Web app (F1–F3), usability, code quality | 20% |
  | Data layer: ingestion, storage design, analytics | 20% |
  | Intelligent features F5–F9 working inside the platform | 20% |
  | Report, demo and viva | 40% |

- **Implication:** every intelligent feature must (a) run inside the app, (b) be evaluated with numbers against a baseline, and (c) be explainable in a viva. A measured, documented feature is worth more than a flashy one that isn't measured.

### What Delve is

Delve is a web platform, mobile-first and installable as a PWA, that also works fully on desktop. University members use it to:
- connect with each other
- post and discuss research ideas in a forum-style **Commons**
- save papers and articles to a shared **Chanakya library**
- search any research topic in one place

For any topic, the platform returns one view with four panels:
1. relevant papers and articles from external scholarly sources
2. relevant items already in the Chanakya library
3. university members who work in that area
4. related posts and discussions

### Schools (the brief's "departments"; use these exact names)

1. School of Engineering
2. School of Management Sciences
3. School of Law, Governance and Public Policy
4. School of Biosciences
5. School of Natural Sciences and Mathematics
6. School of Arts, Humanities and Social Sciences

Roles are `student`, `faculty`, `researcher` and `admin`.

---

## 1. Non-negotiable rules

1. **One Git repo**, with a README covering setup, architecture, and how to reproduce every evaluation result.
2. **Config through env files only.** Commit `.env.example`. Never commit `.env`, API keys or passwords. Add a pre-commit check (e.g. `gitleaks` or a simple grep hook) that blocks obvious secrets.
3. **Runs on a laptop with free and open-source software**, started with one command (`docker compose up` via `make up`). The hosted LLM (Gemini) is optional. With no key and no internet, the app must still work fully on the local fallback model.
4. **Reproducible:** fixed random seeds, a committed seed-corpus snapshot, and `make eval` regenerates every number in the report.
5. **Synthetic data is swappable:** synthetic members and activity live in the same tables as real data, marked `is_synthetic = true`. Replacing them with real data must need **no schema change**.
6. **Raw data is immutable:** external API responses are stored byte-for-byte in object storage before any transformation.
7. **Every library or pretrained model you add** gets a row in `docs/report/libraries.md` saying what it does in the design and why it was chosen. The report requires this.
8. **Locked decisions** (§3, and the Decisions log in `PROGRESS.md`) are not changed without asking the user.
9. **Work phase by phase.** At the end of each phase:
   - run the tests and lint
   - update `PROGRESS.md`
   - commit as `phase N: <summary>`
   - **stop and give the user a short verification checklist** (what to run, what to click, what they should see)

   Continue only when they say so, unless they've told you to run several phases back to back.

---

## 2. Stack (locked)

| Layer | Choice | Notes |
|---|---|---|
| Front end | React 19 + Vite + TypeScript, Tailwind CSS v4, Radix UI primitives, **Motion** (motion.dev), TanStack Query, React Router, lucide-react, vite-plugin-pwa | SPA for fluid, app-like transitions. Self-host the fonts (no runtime Google Fonts) so the app works offline. |
| API types | `openapi-typescript` + `openapi-fetch` generated from FastAPI's OpenAPI | Front-end types never drift from the API |
| Back end | **FastAPI** (Python 3.12), Pydantic v2, SQLAlchemy 2 + Alembic, psycopg 3 | `uv` for dependencies |
| App DB | **PostgreSQL 17 + pgvector** (`pgvector/pgvector:pg17` image) | HNSW indexes on embeddings |
| Object storage | **MinIO** | Buckets: `bronze` (raw), `silver` (Parquet) |
| Analytics | **DuckDB over Parquet** (gold star schema) | Read-only DuckDB file served to admin endpoints |
| Embeddings | **sentence-transformers `all-MiniLM-L6-v2`** (384-d, CPU) | Install the CPU-only torch wheel to keep images small. Cache the model in a volume. |
| Lexical search | **BM25 via `bm25s`** | Real BM25. Postgres `ts_rank` is not BM25. Indexes persisted to disk and rebuilt after ingestion. |
| Reranker (optional) | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Only used in F8 if time allows |
| LLM (F8) | **Pluggable provider.** Default **Gemini Flash** at low thinking via `google-genai`; fallback a **small local model via Ollama**; final fallback **extractive answer** | See §8.7 |
| Mining | pandas, NetworkX, scikit-learn, datasketch, mlxtend, rapidfuzz | |
| Scheduling | **APScheduler** in a `worker` service | |
| Charts (admin) | Recharts, themed per DESIGN.md | |
| Packaging | **Docker Compose**, plus a `Makefile` | |

### Docker Compose services

| Service | What it runs |
|---|---|
| `db` | Postgres + pgvector |
| `minio` | Object storage, plus a one-shot `minio-init` that creates the buckets |
| `api` | FastAPI app |
| `worker` | APScheduler jobs (ingestion, PageRank, recommendations, trends, spam, warehouse) |
| `web` | Built SPA served by nginx in prod mode. `make dev` runs Vite with HMR instead. |
| `ollama` | Optional, behind the compose profile `local-llm` |

On macOS it is better to run Ollama natively and point `OLLAMA_BASE_URL` at `host.docker.internal`, because Docker on Mac has no GPU access. Document both options.

### Environment variables (`.env.example`)

```
# core
APP_ENV=dev
SECRET_KEY=change-me
DATABASE_URL=postgresql+psycopg://delve:delve@db:5432/delve
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=delve
MINIO_SECRET_KEY=delve-secret
SEED_PASSWORD=change-me            # password for all synthetic demo accounts

# external sources
OPENALEX_API_KEY=                  # required by OpenAlex since Feb 2026 (free key at openalex.org/settings/api)
SEMANTIC_SCHOLAR_API_KEY=          # optional; unauthenticated calls share a public pool
CONTACT_EMAIL=                     # sent in User-Agent for polite API use

# LLM
LLM_PROVIDER_ORDER=gemini,ollama,extractive
GEMINI_API_KEY=
GEMINI_MODEL=gemini-flash-latest   # confirm the current Flash model ID in Google AI Studio and pin it
GEMINI_THINKING=low
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=llama3.2:3b           # pick by RAM: 1B to 3B models suit 8 to 16 GB laptops
LLM_OFFLINE=false                  # true = skip hosted providers entirely

# features
LIVE_FEDERATED_SEARCH=true         # query OpenAlex/arXiv live in F5, with timeout
```

### Facts verified on 23-11-2026 (re-check if anything fails)

- **OpenAlex** has required an API key for all requests since 13 Feb 2026. The key is free and comes with a daily usage budget, so use `per_page=100` and batch DOI lookups (up to 100 per call) to make the budget go further. The full dataset is also available as a CC0 snapshot.
- **Semantic Scholar:** unauthenticated users share a public rate-limit pool. A free API key gives a dedicated 1 request/second. Use batch endpoints for enrichment.
- **arXiv API:** be polite, with no more than 1 request every 3 seconds and a single connection.
- **Gemini:** free-tier limits are per model and per project, and can be very low (some Flash models allow only a few requests per minute and a few dozen per day). Design for this: cache responses, handle 429s by falling back, and never call Gemini in a tight loop.

---

## 3. Locked product decisions (from the user)

- **Mobile-first, also designed for the web experience.** The flow is styled after **Threads**.
- **Minimal visual design, polished motion.** It must feel like a real, finished app.
- **Colour:** monotone with a hint of **Chanakya gold `#AC8500`**. Tokens are in DESIGN.md.
- **Navigation is a floating dock** containing Home, Commons, Library and Compose, with a **Search button at the end**. Profile and notifications live on the header avatar and bell.
- **Search interaction:** tapping the dock's search button morphs the dock into a full-width search bar.
  - On mobile, the keyboard opens immediately (synchronous `focus()` in the tap handler).
  - The bar rides above the keyboard (`visualViewport`).
  - Desktop gets the same morph into a centred search layer, with `/` and ⌘K shortcuts.
  - Full spec in DESIGN.md §6.
- **Commons** is the forum where every post ends up for discussion.
- **Search (F5)** is hybrid:
  - BM25 plus dense vectors, merged with **Reciprocal Rank Fusion**
  - plus **PageRank** as a ranking signal
  - de-duplication by **exact ID, then MinHash + LSH**
  - author **entity resolution**
- **PageRank runs on two graphs:** the **citation graph** (papers) and the **member graph** (follows, co-saves, replies).
- **Research assistant (F8)** is RAG with **Gemini Flash (low thinking)** by default, a **small local model via Ollama** as fallback, and visible passages and citations.
- **Admin analytics dashboard (F9)** is built **natively in the React app** (not Streamlit or Metabase).
- **Recommendations, author linking, spikes, spam, ingestion and the evaluation plan** are approved as specified below.
- **Visual and component refinements** come from the user after the initial build. Build to DESIGN.md now, and keep components easy to restyle (tokens, no hard-coded colours).

---

## 4. Repository layout

```
delve/
├─ CLAUDE.md  MAIN_PROMPT.md  DESIGN.md  PROGRESS.md  README.md
├─ docker-compose.yml  Makefile  .env.example  .gitignore  .pre-commit-config.yaml
├─ backend/
│  ├─ pyproject.toml  alembic.ini  alembic/
│  └─ delve/
│     ├─ api/            # FastAPI routers: auth, users, follows, posts, comments, votes,
│     │                  # library, papers, search, recs, trends, assistant, admin, notifications
│     ├─ core/           # settings, security (argon2, JWT), deps, logging, rate limiting
│     ├─ db/             # SQLAlchemy models, session, repositories
│     ├─ ingest/         # sources/{openalex,arxiv,semantic_scholar,rss}.py, bronze.py,
│     │                  # silver.py, load.py, state.py, resolver.py (DOI/arXiv/URL)
│     ├─ synth/          # synthetic university generator + planted ground truth
│     ├─ text/           # normalisation, chunking, embeddings service
│     ├─ search/         # bm25_index.py, dense.py, rrf.py, federated.py, unified.py
│     ├─ dedup/          # minhash_lsh.py, canonicalise.py, authors.py (entity resolution)
│     ├─ graph/          # pagerank.py (citation + member), communities.py (Louvain)
│     ├─ recs/           # content.py, itemitem.py, fpgrowth.py, people.py, blend.py, coldstart.py
│     ├─ trends/         # counts.py, trending.py, spikes.py, sketches.py (Count-Min, HLL)
│     ├─ moderation/     # features.py, isolation_forest.py, rules.py
│     ├─ rag/            # retrieve.py, rerank.py, prompt.py, providers/{base,gemini,ollama,extractive}.py,
│     │                  # citations.py, cache.py
│     ├─ warehouse/      # export_silver.py, build_gold.py (DuckDB star schema), topic_clusters.py
│     ├─ jobs/           # APScheduler entrypoint + job definitions
│     └─ tests/
├─ frontend/
│  ├─ package.json  vite.config.ts  index.html
│  └─ src/
│     ├─ app/            # router, providers, layout shells (AppShell, AdminShell)
│     ├─ design/         # tokens.css, motion.ts, typography, theme provider
│     ├─ components/     # Dock, SearchSurface, PostItem, PaperCard, Sheet, Tabs, ...
│     ├─ features/       # home, commons, library, paper, profile, search, ask, compose,
│     │                  # notifications, onboarding, auth, settings, admin/*
│     ├─ api/            # generated client + query hooks
│     └─ lib/
├─ eval/
│  ├─ datasets/          # queries.jsonl, rag_qa.jsonl (hand-checked)
│  ├─ run_*.py           # one runner per component
│  └─ results/           # JSON + summary.md + figures/ (committed)
├─ ground_truth/         # written by the synthetic generator (committed)
├─ data/
│  ├─ snapshots/         # seed_corpus/ raw responses + manifest (committed, compressed)
│  └─ (local volumes: gitignored)
├─ config/               # schools_topics.yaml, feeds.yaml, sources.yaml
└─ docs/
   ├─ architecture.md  data-model.md  demo-script.md
   └─ report/            # report.md (+ sections), libraries.md, figures/
```

### Makefile targets

| Target | What it does |
|---|---|
| `up` / `down` | Start / stop the stack |
| `dev` | Back end in Docker, front end via Vite |
| `migrate` | Run Alembic migrations |
| `seed` | Load the seed corpus. `SOURCE=snapshot` (default, offline) or `SOURCE=live` |
| `ingest` | Incremental refresh from live sources |
| `synth` | Generate the synthetic university and ground truth (deterministic) |
| `jobs` | Run all nightly jobs once: embeddings, BM25, PageRank, recs, trends, spam, warehouse |
| `eval` | All evaluations into `eval/results/` |
| `test` | pytest plus front-end typecheck and lint |
| `reset-demo` | Drop, migrate, seed, synth, jobs: a clean demo state in one command |
| `report-figures` | Regenerate the report figures |

---

## 5. Data model

### 5.1 App database (Postgres)

Use UUID primary keys and `created_at`/`updated_at` everywhere. Every member-generated table has `is_synthetic boolean not null default false`.

**People and graph**
- `schools(id, name, slug)`
- `users(id, email unique, password_hash, name, handle unique, role enum, school_id, bio, interests_text, links jsonb, avatar_url, interest_embedding vector(384), pagerank float, community_id int, onboarded_at, is_synthetic)`
- `topics(id, slug, name, school_id null, parent_id null, embedding vector(384))`. Topics double as tags.
- `user_topics(user_id, topic_id, source enum[onboarding,declared,inferred], weight)`
- `follows_user(follower_id, followee_id, created_at)`
- `follows_topic(user_id, topic_id, created_at)`

**Papers and the library**
- `papers(id, kind enum[paper,article,link], title, abstract, year, venue, doi, arxiv_id, openalex_id, s2_id, url, pdf_url, language, cited_by_count, pagerank float, embedding vector(384), save_count int, canonical boolean default true, merged_into null)`. This is the **canonical record**.
- `paper_sources(paper_id, source enum[openalex,arxiv,semantic_scholar,rss,user], source_id, bronze_key, content_hash, fetched_at, unique(source, source_id))`. This is how "same paper from several sources appears once, with its sources listed" works.
- `authors(id, canonical_name, orcid, openalex_id, s2_id)`
- `author_aliases(author_id, raw_name, normalised, source)`
- `paper_authors(paper_id, author_id, position, raw_name)`
- `member_author_links(user_id, author_id, confidence)`. Links paper authors to Delve members, used for "members who work in this area".
- `citations(citing_id, cited_id)`. In-corpus edges only for PageRank, though `referenced_works` is kept in silver.
- `paper_topics(paper_id, topic_id, score)`
- `collections(id, user_id, name, description, is_private default true)`
- `saves(id, user_id, paper_id, collection_id null, note text null, created_at, unique(user_id, paper_id, collection_id))`. **Notes are private.** They are never exposed to other users, search or the LLM.

**Social**
- `posts(id, author_id, type enum[discussion,question,paper_share], title null, body, is_resolved bool, resolved_comment_id null, embedding vector(384), score_cache, comment_count, upvote_count, is_hidden bool, is_synthetic)`
- `post_topics(post_id, topic_id)`
- `post_attachments(post_id, paper_id null, url null)`
- `comments(id, post_id, parent_id null, author_id, body, embedding, upvote_count, is_hidden, is_synthetic)`
- `votes(user_id, target_type enum[post,comment], target_id, value smallint, created_at, unique(user_id,target_type,target_id))`
- `notifications(id, user_id, type, actor_id, entity_type, entity_id, read_at, created_at)`

**Activity log** (the event stream behind recommendations, trends, spam and the warehouse)
- `events(id bigserial, user_id null, session_id, type enum[view_paper,view_post,view_profile,save,unsave,search,search_click,post_create,comment_create,upvote,follow,ask], entity_type, entity_id, query text null, meta jsonb, ts timestamptz, is_synthetic)`
- Index on `(ts)`, `(user_id, ts)` and `(type, ts)`.
- The real app logs to this exact table, so synthetic and real events are indistinguishable except for the flag.

**Intelligence outputs**
- `rag_chunks(id, paper_id, chunk_ix, text, embedding vector(384))`
- `rag_logs(id, user_id, question, retrieved jsonb, answer, citations jsonb, provider, model, latency_ms, abstained bool, ts)`
- `llm_cache(key_hash primary key, provider, model, response, created_at)`
- `trend_alerts(id, topic_id, day, count, baseline_mean, baseline_std, z, method, status enum[open,acknowledged,dismissed])`
- `flags(id, entity_type enum[user,post,comment], entity_id, score, reasons jsonb, model enum[iforest,rules], status enum[open,confirmed,dismissed], reviewed_by, reviewed_at)`
- `recs_cache(user_id, kind enum[papers,people,posts], items jsonb, computed_at)`
- `paper_also_saved(paper_id, items jsonb, method, computed_at)`

**Pipeline bookkeeping**
- `ingest_state(source, watermark, cursor, updated_at)`
- `ingest_runs(id, source, mode enum[full,incremental], started_at, finished_at, fetched, new, updated, unchanged, failed, status, error)`
- `ingest_manifest(bronze_key primary key, source, run_id, processed_at, content_hash)`

**Indexes:** HNSW (`vector_cosine_ops`) on every embedding column, plus the usual B-trees on foreign keys and timestamps.

### 5.2 Lakehouse layout (medallion)

| Layer | Where | What |
|---|---|---|
| **Bronze** | MinIO `bronze/{source}/{yyyy}/{mm}/{dd}/{run_id}/{n}.json` (arXiv and RSS stored as raw `.xml`) | Raw responses, byte-for-byte, plus a sidecar `.meta.json` (URL, params minus keys, status, headers, fetched_at). |
| **Silver** | MinIO `silver/{entity}/` as Parquet: `works`, `authorships`, `references`, `articles`, plus member-activity exports `users`, `posts`, `comments`, `saves`, `events`, `follows` | Typed, normalised, cleaned. OpenAlex `abstract_inverted_index` is rebuilt into text. DOIs are lowercased without the URL prefix. arXiv IDs have their version suffix stripped. RSS HTML is stripped. |
| **Gold** | `data/warehouse/delve.duckdb` + Parquet | Star schema (§5.3), built by DuckDB reading silver through `httpfs` (S3 endpoint = MinIO). If httpfs causes trouble, mirror silver to a local volume and document why. |

### 5.3 Gold star schema (DuckDB)

**Dimensions**
- `dim_date` (day, week, month, weekday)
- `dim_school`
- `dim_user` (role, school, cohort month, is_synthetic)
- `dim_topic` (topic plus `cluster_l1`, `cluster_l2` from hierarchical clustering)
- `dim_paper` (year, venue, primary topic, source count)

**Facts**
- `fact_event`, one row per event
- `fact_save`
- `fact_post`, with comment and upvote measures
- `fact_interaction`, one row per user-to-user interaction (reply, upvote, follow, co-save) with the actor's school and the target's school. This powers the cross-school collaboration views.

**Views for the dashboard:** topics by school by week, cross-school interaction matrix, most-saved and most-discussed papers, engagement trends, and drill-down university → school → topic → member.

---

## 6. Seed corpus and synthetic university

### 6.1 Seed corpus (F4 seed)

- Configure `config/schools_topics.yaml` with 5–8 research topics per school, deliberately including cross-school overlaps. Starter set (adjust freely):

  | School | Topics |
  |---|---|
  | Engineering | machine learning, NLP, computer vision, data mining, distributed systems, robotics, VLSI, renewable energy systems |
  | Management Sciences | operations research, supply chain, behavioural finance, marketing analytics, organisational behaviour, fintech |
  | Law, Governance and Public Policy | AI governance, data protection law, public policy evaluation, constitutional law, climate policy, competition law |
  | Biosciences | genomics, bioinformatics, microbiology, immunology, synthetic biology, neuroscience |
  | Natural Sciences and Mathematics | quantum computing, condensed matter, graph theory, statistics, climate science, applied mathematics |
  | Arts, Humanities and Social Sciences | digital humanities, computational social science, linguistics, Indian philosophy, development economics, history of science |

  Overlaps such as AI governance, bioinformatics and computational social science make the collaboration analytics interesting.

- **Target 1,500–3,000 papers** (the brief's floor is 500), with abstracts.
  - Pull from **OpenAlex** per topic using search or topic filters, recent years first, with an abstract required.
  - Add **arXiv** categories for the Engineering and Sciences topics.
  - **Expand one hop through citation neighbourhoods**: fetch `referenced_works` of top papers via batched ID lookups. This gives the citation graph enough in-corpus edges for PageRank to mean something. Log the in-corpus edge count and average degree.
- **Semantic Scholar:** batch-enrich a subset (citation counts, external IDs). The overlap between sources is also what produces natural duplicates.
- **RSS:** 8–15 curated feeds in `config/feeds.yaml` (technical blogs, university and research news). Check each feed's terms. No scraping of sites whose terms forbid it.
- **Snapshot:** after the first live pull, write the bronze objects plus the manifest to `data/snapshots/seed_corpus/` (compressed, committed). `make seed` defaults to replaying the snapshot through the same pipeline, so anyone can reproduce the project without API keys.

### 6.2 Synthetic university (`backend/delve/synth/`, `make synth`, seed = 42)

- **Members:** about 120 across the 6 schools (brief floor: 50 across 6).
  - Role mix: about 65% students, 20% faculty, 10% researchers, plus 2 admins.
  - Interests are drawn from the member's own school's topics, with about 15% cross-school.
  - Faculty and researchers get 2–6 `member_author_links` to authors in the corpus, so the "members who work in this area" panel is populated.
- **Follows:** a preferential-attachment-style graph, denser within schools, plus topic follows from interests.
- **Activity window:** 6 months ending 15-11-2026.
  - Volume: at least 2,500 posts and comments, and at least 15,000 events (saves, views, searches, search clicks, upvotes).
  - Weekly seasonality: weekday peaks, a weekend dip, an exam-period lull.
  - Paper popularity follows a Zipf-like distribution. Members save papers in their own areas.
- **Post text:**
  - Template-driven, using topic-specific phrase banks and real paper titles and abstract snippets, so posts are searchable and on-topic.
  - Post types: discussion 50%, question 30% (about 40% resolved), paper_share 20%.
  - Optional `--llm-enrich N` rewrites N posts through the LLM provider. Results are cached to a committed `data/synth_cache.jsonl`, so generation stays deterministic without calling the LLM again.
- **Demo accounts:** documented in the README, all using `SEED_PASSWORD`. At minimum one admin, one faculty member, one student, and one brand-new student with no history (for the cold-start demo).

### 6.3 Planted ground truth (written to `ground_truth/`, committed)

| File | Contents |
|---|---|
| `duplicates.csv` | About 80 injected duplicate papers: casing and punctuation changes, a dropped or added subtitle, a preprint-vs-published title tweak, a missing DOI, a different source ID. Columns `dup_paper_source_id, true_canonical_id, variant_type`. |
| `author_variants.csv` | About 100 alias rows ("A. Kumar", "Kumar, Anil", accent and initial variants), **plus about 15 homonym traps** (different people with the same name). Columns `raw_name, source, true_author_id`. |
| `spam_accounts.csv` | About 8 accounts in four behaviours: link-spam, duplicate cross-posting, a 3-account vote ring, burst posting. They have realistic normal-looking profiles. |
| `spikes.csv` | 4–5 topic spikes as `topic, start_day, duration_days, magnitude`, some on weekdays, some on weekends, and one gradual ramp. |

The generator also writes `ground_truth/README.md` describing each planting procedure.

---

## 7. Feature specifications F1–F4

### F1. Accounts and profiles
- Email and password registration. Passwords are hashed with argon2. Auth uses JWT access plus refresh tokens in httpOnly, SameSite=Lax cookies. Login is rate-limited.
- Roles are enforced server-side. Admin routes require the `admin` role.
- **Onboarding** has 4 steps: role → school → interest chips (topics from the school, plus search for others, plus free text) → follow suggestions (people and topics). It must be skippable after the school step. The data it collects seeds cold-start recommendations.
- **Profile:** name, handle, role badge, school, bio, interests (free text plus tags), publication or personal links, followers and following counts. Tabs: Posts, Replies, Library (public collections), About.
- Follow and unfollow both members and topics.

### F2. Posts and discussions (Home and Commons)
- **Compose** (sheet on mobile, dialog on desktop):
  - choose a type (Discussion, Question, Paper share), with an optional title for Questions
  - write the body in Markdown, rendered and sanitised
  - add 1–5 topic tags, with autocomplete and suggested tags from embedding similarity
  - attach papers from your library or by URL, DOI or arXiv ID
- **Threads-style post view:** comments and nested replies (2 visible levels, then "view more"), and upvotes on posts and comments. The asker or an admin can mark one comment as the answer, which sets `is_resolved`.
- **Home feed** has two tabs:
  - **For you:** candidates from followed people, followed topics and post recommendations (F6), ranked by `recency_decay × (engagement + affinity)`, with dedup and diversity (at most 2 consecutive posts from one author).
  - **Following:** reverse chronological.
- **Commons** is the forum of all posts:
  - Sorting: **Hot** (`(upvotes + comments·0.5) / (age_hours + 2)^1.5`), **New**, **Top** (7d / 30d / all), **Unanswered** (questions not resolved).
  - Filters: school, topic, type.
  - A topic page is Commons pre-filtered to one topic, with Follow, trending state and related papers.
- Log every create, view and upvote action to `events`.

### F3. Library
- Save from any paper card, or add by **URL, DOI or arXiv ID** through `ingest/resolver.py`:
  - **DOI:** batch lookup in OpenAlex.
  - **arXiv:** arXiv API.
  - **doi.org and arxiv.org URLs:** parse and route to the two above.
  - **Other URLs:** fetch OpenGraph and meta tags (title, description, site) with a 5s timeout and size cap, and store the item as `kind=link`.
  - Each resolved item goes through the same canonicalise → dedup path as ingestion, so a pasted DOI for an existing paper links to it instead of duplicating it.
- **Personal collections** (private by default, optionally public on the profile), with a **private note** per save.
- **Chanakya library:** every saved item appears in the university-wide library with **"saved by N members"**. Sort by most saved, recent, or trending, and filter by school and topic.
- **Paper detail page:**
  - abstract (serif) and source badges for every source the paper was found in
  - authors, linking to member profiles where linked
  - "saved by N", Save and add-to-collection
  - citation counts with cites and cited-by lists from the corpus
  - **"Members who saved this also saved"** (F6)
  - related discussions, and members working on this topic

### F4. External content ingestion (ELT)
- **Extract:** connectors per source, each built from a shared base with:
  - polite rate limiting (per-source token bucket)
  - retries with exponential backoff and jitter (`tenacity`)
  - a User-Agent containing `CONTACT_EMAIL`
  - keys read from env and **stripped from stored metadata**

  Every response is written to bronze before parsing.
- **Transform:** bronze → silver Parquet with explicit schemas. Rebuild OpenAlex abstracts from `abstract_inverted_index`, and normalise IDs, dates, language and authors.
- **Load:** silver → Postgres:
  1. upsert on `(source, source_id)` into `paper_sources`
  2. canonicalise and dedup (F5 dedup pipeline) into `papers`
  3. resolve authors into `authors` and `author_aliases`
  4. write citations
  5. compute embeddings **only for new or changed records**
  6. write RAG chunks
  7. mark the BM25 index dirty
- **Incremental:**
  - a per-source watermark (`from_updated_date` / `from_created_date` for OpenAlex, `submittedDate` ranges for arXiv, `etag`/`last-modified` for RSS) stored in `ingest_state`
  - a content hash that skips unchanged records
  - the manifest skips bronze objects that were already processed
  - idempotent upserts throughout
- **Schedule:** the worker runs nightly incremental ingestion, then the downstream jobs in order: embeddings → BM25 rebuild → dedup sweep → PageRank → recs → trends and spikes → spam → warehouse. Every job writes a run row.
- **Admin "Pipeline health" page:** recent runs, row counts, failures, last watermark per source, corpus totals.

---

## 8. Intelligent features F5–F9 (approved methods)

### 8.1 F5 Unified search

**Query flow:** `GET /api/search?q=&panel=all|papers|library|people|posts&limit=`

1. **Normalise the query.** Detect DOIs and arXiv IDs and short-circuit to an exact match.
2. **Retrieve per panel**, running BM25 and dense retrieval in parallel:

   | Panel | BM25 index over | Dense retrieval over | Notes |
   |---|---|---|---|
   | Papers (external) | title + abstract + author names + venue | pgvector HNSW on `papers.embedding` | **Optional live federated** OpenAlex and arXiv query, 2.5s timeout, cached 24h. Live hits are written to bronze and loaded like any ingested record, so the corpus grows from usage. |
   | Library | Same indexes, restricted to papers with `save_count > 0` | Same | Shows "saved by N" and the user's own collections first |
   | People | name, handle, bio, interests text, topic names | `interest_embedding` | Boosted by member PageRank and by `member_author_links` matching the paper results |
   | Posts | title + body + comment text | post embeddings | Hidden or flagged-confirmed posts excluded |

3. **Fuse** each panel's ranked lists with **RRF**, `score = Σ 1/(k + rank)` with `k = 60`.
4. **PageRank boost:** `final = rrf + λ · pagerank_norm`, using citation-graph PageRank for papers and member-graph PageRank for people.
   - Tune λ on a **dev split** of the query set only (20 dev / 30 test). Report on the test split.
   - Also apply a small save-count prior in the Library panel, and include it in the ablation.
5. **Dedup at display time:** results are canonical papers. Each card lists all its `paper_sources` as badges.
6. **Response:** per-panel items, plus an `explain` object for each item (bm25 rank, dense rank, rrf, pagerank, final). The UI's "Why this result?" popover shows it in dev or demo mode, which is useful in the viva.
7. Log a `search` event, and a `search_click` event when a result is opened (with its rank).

**Performance target:** p95 under 400 ms locally, excluding live federated calls, which stream into the Papers panel when they arrive.

### 8.2 F5 De-duplication and canonicalisation

1. **Exact:** the same normalised DOI, arXiv ID (version stripped), OpenAlex ID or S2 ID means the same paper.
2. **Near-duplicate:**
   - Build word 3-gram shingles from normalised title + first 300 characters of abstract.
   - Compute a **MinHash** (128 permutations, `datasketch`) and put it in an **LSH** index (bands and rows tuned for a target Jaccard of about 0.7).
   - Verify each candidate with title Jaccard plus year (±1) and author-surname overlap.
3. Merge into the canonical record (earliest or richest record wins). Set `merged_into` and keep every source row.
4. **Evaluate** against `ground_truth/duplicates.csv`: precision, recall and F1 across thresholds, against an **exact-title match** baseline. Produce a PR curve figure.

### 8.3 F5 Author entity resolution

1. **Normalise:** Unicode NFKD, strip accents and punctuation, parse "Last, First" formats, extract initials.
2. **Block** on surname plus first initial.
3. **Pairwise features:**
   - Jaro-Winkler on full names (`rapidfuzz`)
   - initial compatibility
   - co-author overlap (Jaccard)
   - affiliation match
   - topic similarity of the authors' papers (embedding centroid cosine)
   - exact ORCID / OpenAlex / S2 ID, which is a hard positive
4. **Decide** with a threshold rule, compared against **logistic regression** trained on a split of the planted data (split by true author).
5. **Cluster** with union-find into `authors`, keeping all variants in `author_aliases`.
6. Homonym traps must not merge, so test them explicitly.
7. **Evaluate:** pairwise precision, recall and F1 against an **exact normalised-name** baseline.

### 8.4 PageRank on two graphs (`graph/pagerank.py`, NetworkX)

- **Citation graph:** directed edges citing → cited, in-corpus only, damping 0.85. Normalise scores to [0, 1] (rank percentile) and store them in `papers.pagerank`.
- **Member graph:** directed and weighted. Follow = 1.0, reply-to = 0.6 per reply (capped), upvote-given = 0.2 (capped), co-save similarity = 0.3 (symmetric, top-k). Store scores in `users.pagerank`.
- **Spam guard:** confirmed spam accounts are excluded, and edges from flagged accounts are down-weighted, so a vote ring can't inflate PageRank. Mention this in the report.
- Both graphs are recomputed nightly. Graph stats (nodes, edges, density, top-10) are logged for the report.

### 8.5 F6 Recommendations

| What | How |
|---|---|
| **User profile vector** | Weighted mean of onboarding interest topic embeddings, declared interests text and saved-paper embeddings, with exponential recency decay on saves |
| **Content-based papers** | Cosine similarity (profile vs paper embeddings), excluding already-saved papers |
| **Item-item collaborative** | Sparse user × paper save matrix, cosine item-item similarity, scores from the user's saves |
| **Association rules** | **FP-Growth** (`mlxtend`) on save baskets per user and per collection. Low `min_support` because the data is sparse; report support, confidence and lift. Powers "Members who saved this also saved", with an item-item similarity fallback when no rule exists for an item. |
| **Blend** | `score = w1·content + w2·itemitem + w3·rules + w4·social (followed members saved it) + w5·popularity/pagerank`, with weights set on a validation split. Each recommendation keeps its **top reason** ("Because you saved X", "Popular in AI governance", "3 people you follow saved this"). |
| **People** | Interest-vector cosine, shared topics, mutual follows (friends of friends) and the same Louvain community, excluding people already followed. The reason is shown ("Also works on bioinformatics"). |
| **Posts (feed)** | Content similarity to the profile, plus engagement, plus a topic-follow match |
| **Cold start** | A new user's onboarding school and interest chips become the starting profile. Until they have 3 saves, the blend leans on school and topic popularity plus trending, and personal signals take over as history grows. **New papers** are covered by the content-based method. |

Results are computed nightly into `recs_cache` and blended online at request time with any fresh saves.

### 8.6 F7 Trends, spikes and spam

**Topic signals:**
- Daily per-topic counts from `events` and `posts`: posts tagged, saves of papers in the topic, searches whose query embedding is nearest the topic.
- **Trending:** exponentially decayed counts over the last 7 days (half-life 2 days), divided by a 28-day baseline, with a minimum-volume floor. Show it in the search surface (before the user types), in the desktop right panel and on topic pages.

**Spike alerts:**
- Deseasonalise by weekday (divide by the weekday mean over the last 8 weeks).
- Compute a rolling 28-day mean and standard deviation, and alert when z ≥ 3 and the count is at or above the floor.
- Compare with an **EWMA control chart**, and with a **fixed-threshold** baseline.
- Alerts go into `trend_alerts`, the admin dashboard, and a notification to followers of that topic.

**Stream-mining demonstration:**
- A **Count-Min Sketch** (implemented in `trends/sketches.py`; small and well tested) maintains approximate topic counts from the event stream.
- A **HyperLogLog** (`datasketch`) estimates distinct users per topic.
- Report the error against exact counts and the memory used. Frame this as the path to scale.

**Spam and abnormal activity:**
- Per-account features over rolling windows:
  - post and comment rate, burstiness (inter-arrival coefficient of variation)
  - link ratio
  - **near-duplicate rate across own posts** (reuses MinHash)
  - average tags per post
  - account age
  - follower/following ratio
  - **vote reciprocity** (vote-ring detector)
  - topic drift from declared interests
- **Isolation Forest** (scikit-learn) gives an anomaly score. **Rules** (rate plus links plus duplicates) are the baseline.
- The admin flag queue shows the score, top contributing features as reasons, and a confirm/dismiss action. Confirming hides content. A person always decides.
- On post creation, a lightweight rate-limit and duplicate rule check also runs.

### 8.7 F8 Research assistant (RAG)

1. **Corpus:** paper and library-item title + abstract chunks in `rag_chunks`. Abstracts are one chunk each. Longer article text uses about 200-token sentence-window chunks with overlap.
   - Excluded from the corpus: private notes, collections, and member posts.
2. **Retrieve:** reuse the F5 hybrid retrieval (BM25 + dense + RRF) over chunks. Take the top 20, optionally rerank with the cross-encoder, and keep the top 6.
3. **Abstain** if the best fused score is below a calibrated threshold, with the reply "I couldn't find enough in the library to answer that", still showing the nearest passages.
4. **Prompt:** a system instruction to answer **only** from numbered passages, cite like `[2]`, be concise, and say so when the passages are insufficient. Then the numbered passages (title, year, authors, text), then the question. Keep the context minimal; there is no chat history beyond the last turn in v1.
5. **Providers** (one interface `generate(prompt, stream=True)`), tried in `LLM_PROVIDER_ORDER`:
   - **Gemini:** `google-genai` SDK, model from `GEMINI_MODEL`, thinking set to low. Check the SDK docs for the correct thinking parameter for the chosen model family.
   - **Ollama:** `OLLAMA_MODEL`.
   - **Extractive:** no LLM. Returns the top passages with a short templated summary, so the feature never dead-ends in a demo.
   - **Fallback triggers:** missing key, `LLM_OFFLINE=true`, network error, timeout (8s to first token), 429 or 5xx.
6. **Stream** with SSE to the UI.
7. **Validate citations:** parse the `[n]` markers. Strip any that don't map to a retrieved passage and record that as a citation error. Return the answer, the citations mapped to papers, the passages, provider, model and latency.
8. **Cache** by `hash(question_normalised + passage_ids + provider + model)` in `llm_cache`. **The evaluation always reads from and writes to the cache**, to protect the free-tier quota.
9. **Privacy:** only public paper and library text is ever sent to a hosted model. Log every call in `rag_logs`.
10. **UI:**
    - the answer streams in with tappable citation chips
    - tapping a chip opens the passage panel at that passage (side panel on desktop, sheet on mobile), each passage with "Open paper" and "Save"
    - a footer shows the provider and model, and a "Regenerate with local model" option

### 8.8 F9 Institutional analytics dashboard (admin, native React)

An `AdminShell` layout (desktop-first; usable on tablet) with these pages, each backed by `/api/admin/*` endpoints that query the **DuckDB gold layer** read-only:

| Page | What it shows |
|---|---|
| **Overview** | KPI tiles (active members 7d/30d, posts, comments, saves, searches, assistant questions) and engagement over time |
| **Topics** | Topics by school over time (heatmap or small multiples) and **hierarchical topic clusters**. Topic vectors are embedding centroids of each topic's papers and posts, clustered with agglomerative Ward linkage, shown as a dendrogram or cluster tree with a silhouette score. |
| **Collaboration** | School × school interaction matrix (heatmap) from `fact_interaction`, and the community map (Louvain) |
| **Library** | Most-saved and most-discussed papers, source mix, ingestion growth |
| **Trends and alerts** | Trending topics, the spike alert timeline with acknowledge/dismiss, Count-Min Sketch vs exact panel |
| **Moderation** | Flag queue (F7) |
| **Pipeline health** | F4 runs |
| **Evaluation** | Renders `eval/results/summary.json`: every metric table in the app, for the viva |

**Drill-down** goes university → school → topic → member, using breadcrumbs and clickable chart marks, with the state kept in the URL.

---

## 9. Evaluation plan (locked)

`make eval` runs every runner. Each writes `eval/results/<component>.json` and contributes to `summary.md` and `summary.json` (tables) and `figures/*.png`. Every result records the git SHA, corpus hash, seed and timestamp.

| Component | Metrics | Baselines / ablations | Ground truth |
|---|---|---|---|
| Search | nDCG@10, MRR, Recall@10/50, latency p50/p95 | BM25 only · dense only · hybrid (RRF) · hybrid + PageRank (· + save prior for Library) | `eval/datasets/queries.jsonl`: 50 queries (20 dev / 30 test). Relevant sets come from OpenAlex topic labels, then are **hand-checked**. |
| Dedup | Precision, recall, F1 across thresholds; PR curve | Exact-title match | `ground_truth/duplicates.csv` |
| Author linking | Pairwise precision, recall, F1; homonym-trap accuracy | Exact normalised-name match; rule vs logistic regression | `ground_truth/author_variants.csv` |
| Recommendations | Hit@10, nDCG@10, catalogue coverage, intra-list diversity; **cold-start breakdown** by history size (0, 1, 3, 5 saves) | Random · popularity · each component alone · blend | Time split: last 4 weeks of saves held out (plus leave-one-out as a check) |
| Spikes | Precision, recall, detection delay (days), false alarms per month | Fixed threshold · z-score · EWMA; Count-Min error vs exact | `ground_truth/spikes.csv` |
| Spam | Precision, recall, F1, ROC-AUC, **PR-AUC**; feature ablation (drop one group at a time) | Rules | `ground_truth/spam_accounts.csv` (split by account, no leakage) |
| RAG | Retrieval Recall@6 (expected source in passages), citation precision (cited passages that support the claim), faithfulness (manual 1–3 rubric on a 20-item sample, recorded in a CSV), abstention correctness, latency | No-retrieval LLM · Gemini vs local fallback · with vs without rerank (if built) | `eval/datasets/rag_qa.jsonl`: 30–50 questions with expected source paper IDs, including 5 unanswerable ones |
| Ingestion | Idempotency (two runs give identical counts and hashes), incremental vs full time, rows per stage, dedup reduction | Full reprocess | Re-run test |
| Topic clustering | Silhouette; qualitative cluster labels | n/a | n/a |

---

## 10. API surface (summary)

All endpoints sit under `/api`. Every route has a Pydantic schema. Errors use a consistent `{error: {code, message}}` shape. Lists are cursor-paginated.

| Area | Endpoints |
|---|---|
| auth | register, login, logout, refresh, me |
| onboarding | onboarding, follow-suggestions |
| users | get, update, posts, replies, collections; follow/unfollow |
| topics | list, get, follow/unfollow, trending |
| posts | feed?tab=, commons?sort=&filters, create, get (with thread), update, delete, resolve |
| comments, votes | create and delete |
| library | saves CRUD, collections CRUD, resolve (URL/DOI/arXiv), chanakya-library |
| papers | get, also-saved, related-posts, members |
| search | unified search, suggest (typeahead) |
| recs | papers, people, posts |
| assistant | ask (SSE stream), history |
| notifications | list, mark read |
| admin | overview, topics, collaboration, library, trends, alerts, flags, pipeline, evaluation, drilldown |

Rate-limit `auth`, `assistant` and `library/resolve`. Sanitise all rendered Markdown. Restrict CORS to the web origin.

---

## 11. Phase plan

Each phase lists its goal, its tasks and its **definition of done (DoD)**. Target days assume starting **Mon 23-11** and submitting **Sat 28-11**. Start the report skeleton (`docs/report/`) in Phase 0, and append notes and decisions to it as you go. Don't leave the report for the end.

### Phase 0: Foundations (Mon 23)
- Repo scaffold per §4: `.gitignore`, `.env.example`, pre-commit (ruff, black or ruff-format, eslint, prettier, secret check), Makefile, docker-compose with healthchecks.
- Back end: FastAPI app factory, settings, `/api/health`, Alembic configured, structured logging.
- Front end:
  - Vite + React + TS + Tailwind v4
  - **design tokens from DESIGN.md** (CSS variables, light and dark)
  - self-hosted fonts and theme provider
  - React Router with the AppShell
  - **the floating Dock and the Search expansion interaction, prototyped with fake results** (the signature interaction, so get it right early on a real phone)
  - PWA manifest stub
- `docs/report/` skeleton with section headings, plus `docs/report/libraries.md` started.
- **DoD:**
  - `make up` brings up all services healthy.
  - The SPA loads, and the dock and search morph work on iOS Safari and Android Chrome: keyboard opens on first tap, bar sits above the keyboard, drag down dismisses.
  - Light and dark mode both work.

### Phase 1: Data model and auth (Mon 23)
- All tables from §5.1 via Alembic, with indexes and HNSW.
- SQLAlchemy models and repositories.
- Seed the `schools` table and the topics from `config/schools_topics.yaml`.
- Auth (register, login, refresh, logout, me), role guard, rate limiting.
- Login and signup screens per DESIGN.md.
- **DoD:** migrations run from empty, a user can sign up and log in, admin-only routes return 403 for non-admins, and pytest covers auth.

### Phase 2: Ingestion and seed corpus, F4 (Mon 23 to Tue 24)
- Source connectors (OpenAlex, arXiv, Semantic Scholar, RSS) with the shared base (rate limit, retry, bronze write).
- bronze → silver (Parquet in MinIO) → load into Postgres.
- Embeddings service (batch, CPU), RAG chunking.
- Exact-ID canonicalisation now. MinHash/LSH comes in Phase 4, but leave the hook in place.
- Watermarks, content hashes, manifest, run log. Worker plus APScheduler.
- First live pull of 1,500–3,000 papers with citation-neighbourhood expansion. Write the snapshot. `make seed SOURCE=snapshot` replays it offline.
- **DoD:**
  - The corpus is loaded with abstracts.
  - Citation edges are counted and logged.
  - Re-running ingestion is idempotent: identical counts, and the test passes.
  - The incremental run fetches only new or changed records.
  - Ingestion runs are visible in the DB.

### Phase 3: Synthetic university and planted ground truth (Tue 24)
- The generator per §6.2 and §6.3, deterministic with `--seed`, documented in `ground_truth/README.md`.
- Inject duplicate papers and author variants **through the ingestion path**, so dedup is tested realistically.
- Generate members, follows, posts, comments, votes, saves, collections and events across 6 months, with weekly seasonality, spikes and spam behaviour.
- **DoD:**
  - `make synth` produces at least 120 members, at least 2,500 posts and comments, and at least 15,000 events.
  - All ground-truth files are written.
  - A sanity report (`docs/report/figures/synth_*.png`) shows activity by week, by school, and the planted spikes.

### Phase 4: Core social app, F1–F3 (Tue 24 to Wed 25)
- Onboarding flow, profiles, follows (members and topics).
- Compose sheet, post detail with Threads-style replies, upvotes, resolve-answer.
- Home (For you with a simple ranking for now, and Following) and Commons (Hot/New/Top/Unanswered plus filters), topic pages.
- Library: save, collections, private notes, resolve by URL/DOI/arXiv, Chanakya library with save counts.
- Paper detail page (without the also-saved block until Phase 6).
- Notifications (polling every 30s).
- Event logging throughout.
- All loading, empty and error states per DESIGN.md.
- **DoD:**
  - Every F1–F3 bullet in the brief can be demonstrated.
  - Every screen has skeleton, empty and error states.
  - Optimistic upvote and save work and roll back on error.
  - Lighthouse PWA and accessibility checks pass the basics.

### Phase 5: Unified search, dedup, author linking, PageRank, F5 (Wed 25)
- BM25 indexes (`bm25s`) for papers, posts and people, rebuilt by a job.
- Dense retrieval via pgvector, RRF fusion, federated live query (flagged), `explain` object.
- MinHash + LSH near-duplicate merge, plus the author entity-resolution pipeline (both run inside ingestion and as a sweep job).
- PageRank on the citation and member graphs. Louvain communities on the member graph.
- Search surface wired to real results: four panels, chips, see-all, "Why this result?" (demo mode).
- Build `eval/datasets/queries.jsonl`, then write the search, dedup and author-linking runners.
- **DoD:**
  - Searching any topic returns all four panels in under 400 ms p95 (local).
  - A paper found in several sources appears once with multiple badges.
  - The three evaluation runners produce their tables.

### Phase 6: Recommendations, F6 (Thu 26)
- Profile vectors, content-based, item-item, FP-Growth, people, posts, the blend with reasons, cold start.
- The nightly job fills `recs_cache` and `paper_also_saved`.
- Wire into the "For you" feed, "Suggested people" (onboarding, desktop right panel, profile), the paper detail "also saved" block, and a "For you" papers rail on the Library page.
- Write the recommendations evaluation runner, with the cold-start breakdown.
- **DoD:**
  - A brand-new demo user gets sensible recommendations straight after onboarding.
  - Reasons are shown.
  - The evaluation table includes random and popularity baselines.

### Phase 7: Trends, spikes and spam, F7 (Thu 26)
- Daily topic counts, trending scores, z-score and EWMA spike detection, alerts and notifications.
- Count-Min Sketch and HLL with error reporting.
- Spam features, Isolation Forest, rules baseline, flag queue API.
- Trending chips shown in the search surface and on topic pages.
- Write the spikes and spam evaluation runners.
- **DoD:**
  - Planted spikes appear as alerts.
  - Planted spam accounts top the flag queue with readable reasons.
  - The evaluation tables are produced.

### Phase 8: Research assistant (RAG), F8 (Thu 26 to Fri 27)
- Retrieval reuse, abstention, prompt builder, the provider chain (Gemini → Ollama → extractive), SSE streaming, citation validator, cache, logs.
- "Ask Delve" mode in the search surface, answer view, passage panel.
- Optional cross-encoder rerank, only if Phases 0–7 are done.
- Write `eval/datasets/rag_qa.jsonl` and the RAG runner. Run it with Gemini and with Ollama (both cached) and with no retrieval.
- **DoD:**
  - The assistant works with Gemini, with `LLM_OFFLINE=true` (Ollama), and with Ollama stopped (extractive).
  - Every citation maps to a visible passage.
  - The evaluation table is produced.

### Phase 9: Warehouse and admin dashboard, F9 (Fri 27)
- Silver export of member activity, then the DuckDB gold star schema build job.
- Topic hierarchical clustering.
- Admin endpoints and the AdminShell pages from §8.8, with URL-state drill-down and the Evaluation page.
- **DoD:**
  - Every F9 bullet can be demonstrated, including drill-down from university to member.
  - The dashboard loads in under 1 s per view on the seeded data.

### Phase 10: Polish, performance and resilience (Fri 27)
- Motion pass against DESIGN.md §5: shared-element transitions, sheet physics, tab underlines, list staggers, reduced motion.
- PWA: icons, offline shell, install prompt.
- Accessibility pass: contrast, focus, labels, keyboard, screen-reader announcements.
- Performance: route-level code splitting, image sizing, query prefetch on hover and touch-start, list virtualisation where lists are long.
- `make reset-demo` verified from a clean clone.
- **DoD:**
  - A fresh clone, `cp .env.example .env`, then `make up && make reset-demo` gives a working demo.
  - There are no console errors.
  - 60 fps on the dock and search animation on a mid-range phone.

### Phase 11: Final evaluation, report, README, demo (Sat 28; submit early)
- `make eval` with a clean run, and the results committed.
- Report sections:
  - architecture diagram
  - data design (ER diagram, medallion, star schema)
  - methods per feature, and why each was chosen
  - evaluation tables and figures
  - limitations (synthetic data, small member graph, sparse FP-Growth, the LLM free-tier data policy)
  - **deployment plan for Chanakya**: university SSO, replacing synthetic data via `is_synthetic` with no schema change, hosting, backups, privacy and the hosted-LLM policy, scaling via the sketches and the ANN index, a moderation workflow
  - `libraries.md`
- README: setup, architecture, demo accounts, reproduce-every-result commands, troubleshooting (Ollama on Mac, API keys).
- `docs/demo-script.md`: a timed 8–10 minute walkthrough, plus likely viva questions with answers.
- **DoD:** the user can reproduce everything from the README alone.

---

## 12. Engineering conventions

- **Python:**
  - Type hints everywhere. Ruff for lint and format. Small, pure functions for the algorithms (easy to test and to explain).
  - Unit tests for: RRF, MinHash/LSH merge, author normalisation and union-find, Count-Min Sketch, spike detector, citation validator, the provider fallback chain, and the resolver parsers.
- **TypeScript:**
  - `strict` mode, no `any`. Components take tokens and never use raw hex. Server state lives in TanStack Query only.
  - Feature folders, each owning its routes, components and hooks.
- **Commits:** small and frequent, `phase N: …` or a conventional `feat:`/`fix:` with a phase tag.
- **Logging:** every job and every LLM call logs duration and outcome. No secrets in logs.
- **Docs:** when you make a non-trivial technical choice, add a one-line entry to the Decisions log in `PROGRESS.md`.

---

## 13. Cut list (only if behind schedule, in this order)

1. Cross-encoder reranker (F8)
2. Live federated search (keep the corpus search; mention federation as future work)
3. Logistic-regression author matcher (keep the threshold rule)
4. EWMA comparison (keep the z-score)
5. HLL (keep Count-Min)
6. Desktop right context panel
7. Secondary motion polish (keep the dock and search morph, sheets and optimistic UI)

**Never cut:**
- any F1–F9 bullet in the brief
- the four-panel search
- the evaluation runners
- the offline LLM fallback
- the README reproduction steps

---

## 14. Start here

1. Read `CLAUDE.md`, this file, `DESIGN.md`, `PROGRESS.md`.
2. Confirm your environment: Docker, Node 20+ with pnpm, Python 3.12 with uv.
3. Begin **Phase 0**. Stop at its DoD and give the user the verification checklist.
