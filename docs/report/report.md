# Delve: the Chanakya University research commons

Data Mining and Warehousing, V Semester B.Tech, summative mini-project. Submitted 28-11-2026.

Every number in this report comes from `make eval` on a clean `make reset-demo` database. The run is recorded in `eval/results/summary.md`, with its git SHA, corpus hash, seed and timestamp. Section 6.1 explains how to reproduce it.

Diagrams are written in Mermaid. GitHub and most Markdown viewers render them.

---

## 1. Introduction and goals

Delve is the research commons asked for in the brief ("Chanakya Research Commons"). It is a mobile-first web app that also installs as a PWA and works fully on a desktop. University members use it to:

- connect with each other (profiles, follows, notifications)
- post and discuss research ideas in a forum, the **Commons**
- save papers and articles to a shared **Chanakya library**, with private notes and collections
- search any research topic in one place

For any topic, one search returns four panels:

1. papers and articles from external scholarly sources
2. items already in the Chanakya library
3. members who work in that area
4. related posts and discussions

The university has six schools: Engineering; Management Sciences; Law, Governance and Public Policy; Biosciences; Natural Sciences and Mathematics; Arts, Humanities and Social Sciences. Members are students, faculty, researchers or admins.

### Goals

The marking scheme weighs the web app, the data layer and the intelligent features at 20% each, and the report, demo and viva at 40%. So every intelligent feature here meets three conditions:

1. It runs inside the app, not only in a notebook.
2. It is measured against a baseline on held-out data.
3. It is simple enough to explain in a viva.

Where a simpler method scored as well as a complex one, we kept the simpler method.

### Scale of the build

| Item | Size |
|---|---|
| Seed corpus | 2,690 real papers from OpenAlex, arXiv, Semantic Scholar and 10 RSS feeds; 5,755 in-corpus citation edges |
| Synthetic university | 121 members across 6 schools, 6 months of activity (about 900 posts, 2,200 replies, 27,000 events) |
| App database | 34 Postgres tables, HNSW vector indexes on 6 embedding columns |
| Warehouse | DuckDB star schema: 5 dimensions, 4 facts, 1 bridge table, 4 dashboard views |
| Tests | 106 pytest tests on a real Postgres and MinIO, plus TypeScript, ESLint and Prettier checks |

---

## 2. Architecture

### 2.1 Services

Everything runs in Docker Compose. `make up` starts the stack and waits until every service is healthy.

| Service | Image | Role |
|---|---|---|
| `db` | `pgvector/pgvector:pg17` | App database. Relational data and vector search share one Postgres. |
| `minio` + `minio-init` | `cgr.dev/chainguard/minio` (pinned by digest) | S3-compatible object store for the bronze and silver layers |
| `api` | Python 3.12, FastAPI | REST + SSE API; in-memory BM25 indexes; read-only access to the warehouse |
| `worker` | same image as `api` | APScheduler: the nightly ingestion and job chain at 02:00 IST |
| `web` | `nginx:stable-alpine` | Serves the built SPA and proxies `/api` (SSE-safe) |
| `ollama` (profile `local-llm`) | `ollama/ollama` | Local LLM fallback (`llama3.2:3b`) |

### 2.2 Architecture diagram

```mermaid
flowchart LR
  subgraph Client["Phone or desktop browser"]
    PWA["React PWA<br/>floating dock, search surface,<br/>service worker"]
  end
  PWA -- "HTTPS /api, SSE" --> WEB["web: nginx"]
  WEB --> API["api: FastAPI<br/>BM25 indexes in memory"]
  API -- "SQL + pgvector" --> PG[("db: Postgres 17<br/>+ pgvector")]
  API -- "read-only" --> GOLD[("gold: DuckDB<br/>star schema")]
  API -- "member links (resolver)" --> BRONZE
  API --> CHAIN{"Ask Delve<br/>provider chain"}
  CHAIN --> GEM["Gemini Flash-Lite<br/>(hosted, optional)"]
  CHAIN --> OLL["ollama: llama3.2:3b<br/>(local)"]
  CHAIN --> EXT["extractive<br/>(no model)"]
  WORKER["worker: APScheduler<br/>nightly 02:00 IST"] -- "polite fetch" --> SRC["OpenAlex · arXiv ·<br/>Semantic Scholar · RSS"]
  WORKER -- "raw bytes" --> BRONZE[("minio: bronze")]
  BRONZE -- "parse" --> SILVER[("minio: silver<br/>Parquet")]
  SILVER -- "load" --> PG
  PG -- "activity export" --> SILVER
  SILVER -- "httpfs" --> GOLD
  WORKER --> PG
```

### 2.3 The nightly chain

The worker runs one chain each night. `make jobs` runs the same chain by hand.

```mermaid
flowchart LR
  I["ingest<br/>(incremental)"] --> E["embeddings"] --> D["dedup<br/>(MinHash + LSH)"] --> A["authors<br/>(entity resolution)"] --> S["spam<br/>(Isolation Forest)"] --> P["PageRank<br/>(2 graphs)"] --> R["recs"] --> T["trends + spikes"] --> W["warehouse<br/>(silver export, gold)"]
```

The order matters. The spam job runs before PageRank because PageRank down-weights flagged accounts. Recommendations read PageRank. The warehouse runs last so the dashboard sees every other job's output. Each job writes an `ingest_runs` row (source `job:<name>`) with its duration and outcome. The admin Pipeline page shows these rows.

### 2.4 Front end

The front end is a React 19 single-page app with TypeScript in strict mode. Server state lives only in TanStack Query. The API client is generated from FastAPI's OpenAPI schema (`make api-types`), so the front-end types always match the API.

- **Navigation:** a floating dock (Home, Commons, Library, Compose, Search). The Search button morphs the dock into a full-width search bar. On a phone the keyboard opens on the same tap, and the bar rides above the keyboard.
- **Search surface:** four panels with chips, "see all" and, in demo mode (`/?demo=1`), a "Why this result?" breakdown of every score. The surface also hosts Ask mode, the research assistant.
- **Design:** a monotone palette plus Chanakya gold, defined as tokens in `frontend/src/design/`. No component uses a raw hex value; an ESLint rule enforces this. Every animation respects `prefers-reduced-motion`.
- **Offline and install:** Workbox precaches the app shell and every route chunk. An offline banner appears when the network drops. Settings offers "Install Delve" when the browser allows it.
- **Accessibility:** an axe-core sweep of 17 pages in light and dark themes reports 0 violations. Every text colour meets WCAG AA contrast.

---

## 3. Data design

### 3.1 App database (Postgres + pgvector)

All primary keys are UUIDs. Every table has `created_at` and `updated_at`. Every member-generated table has `is_synthetic boolean not null default false`. Synthetic and real rows share the same tables, so the synthetic university can be removed or replaced without a schema change (section 8).

The 34 tables fall into six groups:

| Group | Tables |
|---|---|
| People and graph | `schools`, `users`, `topics`, `user_topics`, `follows_user`, `follows_topic` |
| Papers and library | `papers` (canonical records), `paper_sources`, `authors`, `author_aliases`, `paper_authors`, `member_author_links`, `citations`, `paper_topics`, `collections`, `saves` |
| Social | `posts`, `post_topics`, `post_attachments`, `comments`, `votes`, `notifications` |
| Activity log | `events`: every view, save, search, click, post, reply, upvote, follow and ask |
| Intelligence outputs | `rag_chunks`, `rag_logs`, `llm_cache`, `trend_alerts`, `topic_daily`, `flags`, `recs_cache`, `paper_also_saved` |
| Pipeline bookkeeping | `ingest_state` (watermarks), `ingest_runs`, `ingest_manifest` |

Core entities and relationships:

```mermaid
erDiagram
  SCHOOLS ||--o{ USERS : "belongs to"
  SCHOOLS ||--o{ TOPICS : "owns"
  USERS ||--o{ USER_TOPICS : "interested in"
  TOPICS ||--o{ USER_TOPICS : ""
  USERS ||--o{ FOLLOWS_USER : "follows"
  USERS ||--o{ POSTS : "writes"
  POSTS ||--o{ COMMENTS : "has"
  POSTS ||--o{ POST_TOPICS : "tagged"
  TOPICS ||--o{ POST_TOPICS : ""
  POSTS ||--o{ POST_ATTACHMENTS : "attaches"
  PAPERS ||--o{ POST_ATTACHMENTS : ""
  USERS ||--o{ VOTES : "casts"
  USERS ||--o{ COLLECTIONS : "owns"
  USERS ||--o{ SAVES : "saves"
  PAPERS ||--o{ SAVES : ""
  COLLECTIONS |o--o{ SAVES : "files"
  PAPERS ||--|{ PAPER_SOURCES : "seen in"
  PAPERS ||--o{ PAPER_AUTHORS : ""
  AUTHORS ||--o{ PAPER_AUTHORS : "wrote"
  AUTHORS ||--o{ AUTHOR_ALIASES : "known as"
  USERS ||--o{ MEMBER_AUTHOR_LINKS : "is"
  AUTHORS ||--o{ MEMBER_AUTHOR_LINKS : ""
  PAPERS ||--o{ CITATIONS : "cites"
  PAPERS ||--o{ PAPER_TOPICS : ""
  TOPICS ||--o{ PAPER_TOPICS : ""
  PAPERS ||--o{ RAG_CHUNKS : "chunked into"
  USERS ||--o{ EVENTS : "generates"
  USERS ||--o{ FLAGS : "flagged"
```

Design points worth noting:

- **One paper, many sources.** `papers` holds the canonical record. `paper_sources` holds one row per source record, unique on `(source, source_id)`, with the bronze key and a content hash. This is how a paper seen in OpenAlex, arXiv and Semantic Scholar appears once, with its sources listed. A merged duplicate keeps its row with `canonical = false` and `merged_into` pointing at the keeper.
- **Private notes stay private.** A note lives on the member's `saves` row. It is returned only to its owner, never to search, never to other members and never to an LLM.
- **One "unfiled" save per paper.** `saves` is unique on `(user, paper, collection)` with `NULLS NOT DISTINCT`, so a paper can be saved once without a collection and once per collection.
- **Vectors.** `papers`, `rag_chunks`, `posts`, `comments`, `users` (interests) and `topics` carry 384-dimension MiniLM embeddings with HNSW cosine indexes.
- **The event log is the backbone.** The real app writes to `events` exactly as the synthetic generator does, so recommendations, trends, spam detection and the warehouse treat both alike.

### 3.2 Medallion lakehouse

| Layer | Where | What |
|---|---|---|
| **Bronze** | MinIO `bronze/{source}/{yyyy}/{mm}/{dd}/{run_id}/{n}.json` (`.xml` for arXiv and RSS) | Raw API responses, byte for byte, written **before** any parsing. Each has a `.meta.json` sidecar: URL, parameters, status, headers and fetch time, with API keys and cookies removed. |
| **Silver** | MinIO `silver/` as Parquet with explicit schemas | Typed, normalised records: `works`, `authorships`, `references`, `articles`. OpenAlex abstracts are rebuilt from the inverted index. DOIs are lowercased without the URL prefix. arXiv IDs lose their version suffix. RSS HTML is stripped. Also a nightly export of member activity (`users`, `posts`, `comments`, `saves`, `events`, `follows`) with no notes, post text or emails. |
| **Gold** | `data/warehouse/delve.duckdb` + Parquet copies | The star schema below. DuckDB reads silver straight from MinIO through its `httpfs` extension. |

Why this split: bronze lets us re-parse any day's data after a parser fix without calling the source again, and it is what the committed snapshot is made of. Silver is the clean, typed layer that the app database and the warehouse both read. Gold is shaped for analytics, not for the app.

### 3.3 Gold star schema

```mermaid
erDiagram
  DIM_DATE ||--o{ FACT_EVENT : ""
  DIM_DATE ||--o{ FACT_SAVE : ""
  DIM_DATE ||--o{ FACT_POST : ""
  DIM_DATE ||--o{ FACT_INTERACTION : ""
  DIM_USER ||--o{ FACT_EVENT : "actor"
  DIM_USER ||--o{ FACT_SAVE : ""
  DIM_USER ||--o{ FACT_POST : "author"
  DIM_USER ||--o{ FACT_INTERACTION : "actor / target"
  DIM_SCHOOL ||--o{ DIM_USER : ""
  DIM_SCHOOL ||--o{ FACT_INTERACTION : "actor / target school"
  DIM_TOPIC ||--o{ FACT_EVENT : ""
  DIM_TOPIC ||--o{ FACT_SAVE : ""
  DIM_TOPIC ||--o{ FACT_POST : ""
  DIM_PAPER ||--o{ FACT_SAVE : ""
  FACT_POST ||--o{ BRIDGE_POST_PAPER : ""
  DIM_PAPER ||--o{ BRIDGE_POST_PAPER : ""
  DIM_DATE { date date_key PK  date week  date month  int weekday }
  DIM_USER { uuid user_id PK  text role  uuid school_id  date cohort_month  bool is_synthetic  int community_id  float pagerank }
  DIM_TOPIC { uuid topic_id PK  text name  uuid school_id  int cluster_l1  int cluster_l2 }
  DIM_PAPER { uuid paper_id PK  int year  text venue  uuid primary_topic_id  int source_count }
  DIM_SCHOOL { uuid school_id PK  text name }
  FACT_EVENT { bigint event_id PK  date date_key  uuid user_id  uuid school_id  uuid topic_id  text type }
  FACT_SAVE { uuid save_id PK  date date_key  uuid user_id  uuid paper_id  uuid topic_id }
  FACT_POST { uuid post_id PK  date date_key  uuid author_id  uuid topic_id  int comment_count  int upvote_count  bool is_resolved }
  FACT_INTERACTION { date date_key  uuid actor_id  uuid target_id  uuid actor_school_id  uuid target_school_id  text kind }
```

- **Grain.** `fact_event`: one row per event. `fact_save`: one row per save. `fact_post`: one row per post, with comment and upvote counts as measures. `fact_interaction`: one row per member-to-member interaction (reply, upvote, follow, co-save) with both members' schools, which powers the cross-school collaboration views.
- **One topic per fact row.** Each fact carries the entity's primary topic (a paper's highest-scoring topic, a post's first tag, a search's nearest topic). This keeps the star schema single-valued. The trends job keeps the multi-topic attribution.
- **Topic hierarchy.** `dim_topic.cluster_l1` and `cluster_l2` come from Ward hierarchical clustering of topic centroids (section 5.8).
- **Dashboard views:** `v_topic_school_week` (topics by school by week), `v_cross_school` (the interaction matrix), `v_paper_popularity` (most saved and most discussed papers) and `v_engagement_week`. The drill-down university → school → topic → member reads the facts directly.
- **Safe rebuilds.** The job builds the warehouse into a side file and swaps it in with an atomic `os.replace`. The API opens it read-only per request, so a reader never sees a half-built warehouse.

---

## 4. Data acquisition (F4)

### 4.1 Sources and polite extraction

| Source | What we take | Politeness |
|---|---|---|
| OpenAlex | Works per topic (abstract required), plus a one-hop citation expansion: the 800 works our corpus cites most but does not hold, fetched 100 IDs per call | Free API key (required since February 2026); contact email in the User-Agent |
| arXiv | Recent papers in the Engineering and Sciences categories | 1 request per 5 seconds, 90 s timeout; a category that keeps returning 429 is skipped and retried the next night |
| Semantic Scholar | Batch enrichment: external IDs and citation counts | Long backoff on 429 |
| RSS | 10 curated research and university news feeds (`config/feeds.yaml`), newest 30 items each | Headline and a summary clipped to 600 characters only, never the full article |

All connectors share one base class: a per-source token bucket, `tenacity` retries with exponential backoff and jitter on 429/5xx and network errors, and a key-stripping step (`redact`) so API keys never reach storage, logs or error messages. One early run did leak a key: the `httpx` logger printed request URLs at INFO level, including OpenAlex's `api_key` parameter. The key was rotated, the logger set to WARNING, and a regression test added.

### 4.2 ELT path

1. **Extract.** A connector writes each raw response to bronze before parsing it. Only 2xx bodies are stored, so bronze holds exactly the data we parsed.
2. **Transform.** `silver.transform` parses one bronze object into typed Parquet. The silver key mirrors the bronze key, so re-transforming overwrites instead of duplicating.
3. **Load.** `load_works` upserts `paper_sources` on `(source, source_id)` and canonicalises by exact identifier (DOI, arXiv ID, OpenAlex ID, Semantic Scholar ID). Fields merge by source priority: OpenAlex > Semantic Scholar > arXiv > RSS. A richer source overwrites a field; a poorer one only fills gaps. A record whose identifiers match two canonical papers merges them.
4. **Corpus passes** (`finalize`): near-duplicate merge, in-corpus citation edges from every silver `references` row, embeddings and RAG chunks for new or changed papers only, topic assignment, author entity resolution, and a flag that tells the API to rebuild its BM25 indexes.

**Incremental runs.** Each source has a watermark in `ingest_state`:

- OpenAlex filters on `from_publication_date`. The better filter, `from_updated_date`, returns 403 "Plan upgrade required" on the free tier. So new papers are caught, but edits to old papers are not; a full re-seed refreshes those.
- arXiv uses a `submittedDate` range.
- RSS uses `ETag` and `Last-Modified`.
- Semantic Scholar enriches only papers that have no Semantic Scholar record yet.

A watermark advances only if that source's run did not fail, so a failed night re-fetches from the old watermark.

**Idempotency** has two layers. The `ingest_manifest` records every processed bronze key, so a re-run skips objects it has already loaded. The content hash on `paper_sources` (SHA-256 of every loaded field and the author names, excluding fetch time) means that even a forced reprocess finds every record "unchanged" and writes nothing new. Section 6.9 measures both.

### 4.3 Seed corpus snapshot

The first live pull (23-11-2026) produced 2,690 papers (2,626 with an abstract) and 5,755 in-corpus citation edges, an average degree of 4.28. Its 160 bronze responses are committed as one deterministic `bronze.tar.xz` (4.4 MB) plus a `manifest.json` with the SHA-256 of every object. `make seed` replays the snapshot through the same pipeline with no network and no API keys. The restore step checks every object against the manifest, so a corrupted or edited snapshot fails loudly. An offline seed reproduces the live corpus hash `9cdeefcd…2c2a`.

### 4.4 Synthetic university and planted ground truth

`make synth` (seed 42, about 13 seconds) generates the university into the same tables as real data, with `is_synthetic = true`:

- **121 members:** 81 students, 25 faculty, 13 researchers (8 of them spam accounts), 2 admins and 1 cold-start student. Interests come mostly from the member's own school, with about 15% cross-school. Faculty and researchers are linked to 2–6 real corpus authors.
- **Follows:** preferential attachment, denser within schools, plus topic follows from interests.
- **Six months of activity** ending 15-11-2026, with weekday peaks, a weekend dip and an exam-period lull. Paper popularity is Zipf-like within each topic. Posts are built from topic phrase banks and real titles and abstract snippets, so they are searchable and on topic.

The generator also plants known answers for the evaluation, written to `ground_truth/`:

| File | What was planted |
|---|---|
| `duplicates.csv` | 80 duplicate records of real papers: case and punctuation changes, dropped or added subtitles, preprint-style titles, missing DOIs, a different source ID. They enter through the ingestion path as one `user`-source bronze object. |
| `author_variants.csv` | 100 name variants of real authors ("A. Kumar", "Kumar, Anil", accents, initials) plus 15 **homonym traps**: a different person with a real author's exact name, writing in another school's field |
| `spam_accounts.csv` | 8 normal-looking accounts in four behaviours: link spam, duplicate cross-posting, a 3-account vote ring, burst posting |
| `spikes.csv` | 5 topic spikes, on weekdays and weekends, including one gradual ramp, with the ratio that actually landed |

Ground-truth IDs are stable (`openalex:W…`, `synth:homonym-NN`), so the files are byte-identical across runs on the same corpus.

---

## 5. Methods: what each feature does, and why this method

### 5.1 Unified search (F5)

Each of the four panels runs two retrievers and fuses them:

- **BM25** (`bm25s`, Lucene variant, English stopwords, Snowball stemming) over title + abstract (papers), body (posts) or name + bio + interests (people).
- **Dense retrieval:** MiniLM query embedding, pgvector cosine search on the HNSW index.
- **Reciprocal rank fusion:** `score = Σ w_i / (60 + rank_i)`. The dense list's weight `w = 8` was tuned on the dev queries.
- **PageRank and save prior** as small additive boosts, adopted only if they raise dev nDCG@10 by at least 0.005.

A DOI or arXiv ID in the query short-circuits to an exact lookup. Every result carries an `explain` object (BM25 rank, dense rank, RRF score, PageRank, prior, final score), shown as "Why this result?" in demo mode.

**Why.** BM25 is strong on names, acronyms and rare terms; dense vectors are strong on paraphrase and topic-level meaning. RRF combines ranked lists without calibrating their incomparable scores, and it has one well-known constant. Plain, unweighted RRF lost to dense retrieval alone on our topic queries, so we weighted it rather than dropping BM25, which still adds recall at depth. The BM25 indexes live in the API process and rebuild when a panel's rows change (checked every 15 seconds), so a new post is searchable within 15 seconds without a search server.

**Cut:** live federated search of OpenAlex and arXiv at query time (cut list #2). The Papers panel searches the ingested corpus.

### 5.2 De-duplication and canonicalisation (F5)

1. **Exact identifiers** at load time (DOI, arXiv, OpenAlex, Semantic Scholar IDs).
2. **Near-duplicates:** word 3-gram shingles of the title plus the first 300 abstract characters → MinHash (128 permutations) → LSH with 14 bands × 9 rows, which targets Jaccard 0.7.
3. **Verification** of each candidate pair: title Jaccard ≥ 0.7 or one title wholly inside the other, no conflicting numbers in the titles ("Cancer statistics, 2019" vs "2018"), years within 1, and a shared author surname.

The keeper is the real (non-synthetic), oldest record. Saves and post attachments move to it.

**Why.** MinHash + LSH finds similar pairs without comparing all n² pairs, and its threshold has a direct meaning (estimated Jaccard). It is the method taught in the course. The verification rules come from failure cases: numbered annual reports and series titles look identical to shingles.

### 5.3 Author entity resolution (F5)

Author mentions from every source's silver authorships (about 14,000) are **blocked** on surname + first initial. Inside a block:

- **Hard IDs decide** when present: the same OpenAlex/Semantic Scholar/ORCID ID is the same person; two different IDs from one source are two people.
- Otherwise a **threshold rule**: compatible given names (initials agree), Jaro-Winkler ≥ 0.85 for full names, **plus context**: a shared co-author, or paper-embedding cosine ≥ 0.6 (≥ 0.8 when only initials are known).
- **Union-find** merges matching pairs into people, but never joins two clusters with conflicting hard IDs.

A **logistic regression** on the same pair features, trained on half of the planted people and tested on the other half, is the comparison.

**Why.** Name similarity alone cannot separate two different people with the same name, which is exactly what the homonym traps test. Context (co-authors, topic) can. The rule is explainable line by line; the regression checks that the rule is not over-fitted. Affiliation would be a useful feature but is not in silver. Section 6.3 notes that the rule was adjusted after looking at misses, so its number is optimistic.

### 5.4 PageRank on two graphs

- **Citation graph:** papers, with in-corpus citation edges. Score shown on papers and used as a search boost.
- **Member graph:** weighted edges for follow (1.0), reply (0.6, capped at 3), upvote (0.2, capped at 1.0) and co-save (0.3, to the 5 most similar savers). Louvain finds communities, which feed people recommendations and the admin community map.

Scores are stored as rank percentiles so they share the [0, 1] scale of the other boosts. **Spam guard:** members with an open spam flag have their outgoing edges weighted 0.2×, and confirmed spam is removed, so a vote ring cannot raise itself.

**Why.** PageRank is the standard link-analysis method from the course and has a clear meaning: importance passed along edges. The graphs are small (about 2,700 and 121 nodes), so NetworkX computes both in well under a second.

### 5.5 Recommendations (F6)

Five scorers, each scaled to [0, 1] per member, then blended:

| Scorer | Idea |
|---|---|
| Content | Cosine between the member's profile vector and each paper. The profile is a weighted mean of interest-topic embeddings, the interest-text vector and recency-decayed saved-paper embeddings (half-life 30 days). |
| Item-item | Sum, over the member's saves, of item-item cosine similarity on the member × paper save matrix |
| Rules | Best FP-Growth confidence among rules whose antecedent the member saved (baskets = members and collections; support ≥ 3 baskets, itemsets up to 3, lift > 1) |
| Social | Followed members who saved the paper (3 or more = 1) |
| Popularity | Recency-decayed save count plus PageRank, ×0.25 outside the member's topics |

**Blend.** Warm members use weights tuned on a validation window by grid search. Cold members (no saves) use fixed weights: content 0.4 (from onboarding topics and school) and popularity 0.6. The weights slide linearly from cold to warm over the first 3 saves. Each recommendation shows the largest weighted term as its reason ("Because you saved…", "Popular in Genomics").

People recommendations score 0.4 × interest-vector cosine + 0.3 × shared topics + 0.2 × friends of friends + 0.1 × same Louvain community + 0.05 × same school. They leave out admins, members already followed and confirmed spam. Post recommendations feed the Home "For you" feed. A nightly job fills `recs_cache` and `paper_also_saved`; the API recomputes online for a member who saved or onboarded since the last run.

**Why.** Each scorer covers a different signal, and each is a course method (content-based filtering, collaborative filtering, association rules). The blend lets the evaluation show which signal carries weight. The cold-start rule follows the standard advice: lean on popularity and declared interests until the member has history.

### 5.6 Trends, spikes, stream sketches and spam (F7)

**Trends.** `topic_daily` counts, per topic and IST day, the **distinct members** who posted, saved, searched (query mapped to its nearest topic, cosine ≥ 0.3), viewed or clicked a paper on that topic. The trending score is the decayed 7-day member count over the 28-day baseline.

Why distinct members: one session emits several same-topic events, so raw counts are clumpy. On raw counts the z-score method raised 25.3 false alarms per month; on distinct members, 4.5 (section 6.6). It also means one account alone cannot fake a trend.

**Spike detection.** Counts are divided by a university-wide weekday index, to remove the weekly cycle. Two detectors run on a rolling 28-day baseline of prior days:

- **z-score:** alert when `(x − mean) / std ≥ 3` (std floor 1, at least 5 members)
- **EWMA:** λ = 0.3, control limit L = 3

A fixed threshold is the baseline. z-score alerts notify the topic's followers, but only for alerts dated within the last 2 days, so a history rebuild never sends old alerts.

**Stream sketches.** A **Count-Min Sketch**, implemented in-house (`trends/sketches.py`, keyed BLAKE2b with double hashing), estimates topic-day counts in a fixed amount of memory. A **HyperLogLog** (`datasketch`) estimates distinct members. Both are measured against exact counts (section 6.6). They show how the trends job would scale to a stream too large to count exactly.

**Spam detection.** Eleven account features in four groups:

| Group | Features |
|---|---|
| Rate | posts and comments per day of account age; the busiest 24 hours; the busiest 7 days; burstiness (coefficient of variation of the gaps between posts) |
| Content | share of items carrying a link; near-duplicate rate (MinHash, Jaccard ≥ 0.7, between the member's own items); topics per post |
| Social | following / (followers + 1); vote reciprocity (share of the member's upvotes going to members who have upvoted them back at least 3 times) |
| Profile | account age; topic drift (share of posts outside the member's declared topics) |

The rate features use rolling windows, so an account that spammed once in July still stands out in November.

An **Isolation Forest** (300 trees, fixed seed) scores accounts with at least 3 posts and comments. Quiet readers are left out because doing nothing is also unusual, and the forest ranked them next to spammers. It flags at score ≥ 0.5, the boundary from the original paper, not a tuned value. The **rules baseline** flags on any of: 10 or more items within 24 hours, links in at least half of 5 or more items, or near-copies in at least 30% of 3 or more items. A flag only enters the moderation queue; **a person decides**. Confirming hides the member's content; dismissing keeps it.

**Why.** Spam has very few labelled examples, so an unsupervised anomaly detector fits better than a classifier. Isolation Forest is fast and its scores can be explained with the feature values. Rules are the obvious baseline that a moderator would write first.

### 5.7 Research assistant: Ask Delve (F8)

```mermaid
flowchart LR
  Q["question"] --> RET["retrieve: BM25 + pgvector<br/>over rag_chunks, weighted RRF"] --> TOP["top 20 → keep 6 passages"]
  TOP --> ABS{"best cosine<br/>≥ 0.41?"}
  ABS -- no --> NO["abstain:<br/>'not in the library'"]
  ABS -- yes --> G["Gemini Flash-Lite"]
  G -- "error / no first token in 8 s" --> O["Ollama llama3.2:3b"]
  O -- "error / no first token in 60 s" --> X["extractive:<br/>best sentence of top 3 passages"]
  G & O & X --> V["citation validator:<br/>strip [n] outside 1..6"] --> A["streamed answer<br/>with citation chips"]
```

- **Retrieval** reuses the Papers search (section 5.1) over about 2,700 abstract chunks.
- **Abstention** uses the best passage's cosine similarity, not the fused score. RRF is rank-only, so its top score is the same whether or not anything relevant exists. The threshold 0.41 was tuned on 20 dev questions.
- **Prompt:** answer only from the numbered passages, cite as `[n]`, say so when the passages do not answer.
- **Provider chain:** Gemini → Ollama → extractive. Any provider error falls back, not only timeouts. A provider failing mid-answer sends a `reset` event, and the next one starts again from the beginning, so an answer never mixes two models. The UI shows which provider is working ("Gemini isn't answering, asking the local model…").
- **Citations:** an `[n]` that does not match one of the 6 passages is removed and counted. The UI never shows a chip without a passage.
- **Cache and logs:** answers are cached by (prompt version, normalised question, chunk IDs, provider, model). Every ask goes to `rag_logs` with provider, latency and outcome.
- **Privacy:** only abstracts of public papers are sent to the hosted model. Notes, collections and posts never are.

**Why.** Retrieval-augmented generation keeps answers grounded in the library and makes every claim checkable through its citation. The three-step chain meets the requirement that the app runs fully offline: with no Gemini key and no Ollama, the extractive mode still answers with valid citations.

**Cut:** the optional cross-encoder reranker (cut list #1).

### 5.8 Warehouse and institutional analytics (F9)

The admin dashboard is built natively in React on the DuckDB star schema. It has eight pages: Overview (KPIs, drill-down), Topics (topics × schools heatmap, topic clusters), Collaboration (cross-school matrix, community map), Library (most saved and discussed papers), Trends & alerts, Moderation (flag queue), Pipeline (job and ingestion runs) and Evaluation (this report's numbers). Every API call behind it takes 50 ms or less.

**Topic clustering.** Ward hierarchical clustering on topic centroids (mean embedding of each topic's papers and posts). The coarse cut takes the best silhouette for k in 2–8, the fine cut for k in 9–16. Each cluster is named after the topic nearest its centroid. These give `dim_topic.cluster_l1` and `cluster_l2`.

**Why.** Ward merges clusters with the smallest increase in variance, which gives compact, balanced groups. The dendrogram is easy to read in a report. Silhouette is the standard internal measure when no labels exist.

---

## 6. Evaluation

### 6.1 Set-up and reproduction

`make reset-demo` builds a clean database from the committed snapshot (corpus hash `9cdeefcd…2c2a`, 2,690 papers, 5,734 in-corpus citation edges), then `make eval` runs every evaluator and writes `eval/results/*.json`, the figures and `eval/results/summary.md`. Each block of the summary records its git SHA, corpus hash, seed (42) and timestamp.

Three rules hold for every component:

1. **Held-out data.** Settings are tuned on a dev or validation split and reported on a separate test split.
2. **A baseline.** Every method is compared with the simplest reasonable alternative.
3. **Production matches tuned.** The search, recommendation and RAG evaluators read the constants the app actually uses and record whether they equal the tuned values. All three are `true` in the submitted run.

A setting changes only if it improves the dev metric by at least **0.005**, our noise floor. Below that, the simpler setting stays.

### 6.2 Unified search

30 test queries for the Papers panel and 29 for the Library panel. Relevance labels come from OpenAlex topic labels (`eval/datasets/README.md`).

| Panel | Method | nDCG@10 | MRR | Recall@10 | Recall@50 |
|---|---|---|---|---|---|
| Papers | BM25 only (baseline) | 0.445 | 0.631 | 0.302 | 0.747 |
| Papers | Dense only | 0.652 | 0.867 | 0.446 | 0.849 |
| Papers | Hybrid, plain RRF | 0.554 | 0.719 | 0.392 | 0.865 |
| Papers | **Hybrid, weighted RRF (w = 8), production** | **0.637** | 0.850 | 0.433 | **0.870** |
| Papers | + PageRank (λ = 0.005, fixed) | 0.632 | 0.817 | 0.436 | 0.869 |
| Library | BM25 only (baseline) | 0.538 | 0.635 | 0.619 | 0.873 |
| Library | Dense only | 0.717 | 0.837 | 0.765 | 0.977 |
| Library | Hybrid (w = 8) | 0.710 | 0.805 | 0.779 | 0.977 |
| Library | **Tuned: PageRank λ = 0.001, save prior μ = 0.01, production** | 0.693 | 0.782 | 0.766 | 0.977 |

![Search ablation](../../eval/results/figures/search_ablation.png)

- Weighted RRF lifts nDCG@10 from 0.445 (BM25) to 0.637. It also has the best Recall@50 (0.870): BM25 finds relevant papers the dense model misses.
- Dense alone scores slightly higher nDCG@10 (0.652). The labels are topical, which favours dense matching (section 7). Plain RRF, which gives BM25 equal weight, drops to 0.554.
- PageRank did not improve Papers search on dev by 0.005, so λ = 0.
- For the Library, λ = 0.001 and μ = 0.01 raised dev nDCG@10 by 0.0105, so they are in production. On test they score 0.693, below plain hybrid (0.710). With 29 queries this gap is within noise. We kept the dev choice and report the test number as it is.
- All four panels answer in **44 ms p50, 50 ms p95** (50 queries, in-process).

### 6.3 De-duplication and author entity resolution

**De-duplication**, on the 80 planted duplicates (`ground_truth/duplicates.csv`):

| Method | Precision | Recall | F1 |
|---|---|---|---|
| Exact normalised title (baseline) | 0.148 | 0.449 | 0.222 |
| MinHash + LSH, no verification (J ≥ 0.7) | 0.673 | 0.986 | 0.800 |
| **MinHash + LSH + verify, production (J ≥ 0.7)** | **0.788** | **0.971** | **0.870** |
| MinHash + LSH + verify, best F1 (J ≥ 0.8) | 0.817 | 0.971 | 0.887 |

![Dedup precision-recall](../../eval/results/figures/dedup_pr.png)

The verification rules (year, numbers, authors) cut the candidate pairs from 101 to 85 and raise precision from 0.673 to 0.788, at the cost of one true pair. J ≥ 0.8 would add 0.017 F1 on this set. We report it, but do not move the production threshold on test labels.

**Author resolution**, on 100 planted name variants and 15 homonym traps:

| Method | Precision | Recall | F1 | Homonym traps kept apart |
|---|---|---|---|---|
| Exact normalised name (baseline) | 0.750 | 0.600 | 0.667 | 0/15 |
| **Threshold rule, production** | **1.000** | 0.871 | 0.931 | **15/15** |
| Logistic regression | 1.000 | 0.986 | 0.993 | 15/15 |

The exact-name baseline merges every homonym trap. The rule uses co-authors and topic as context, so it keeps all 15 apart. The rule was adjusted after inspecting misses on this planted set, so its score is optimistic. The logistic regression scores higher, which shows the features carry the signal. We kept the rule because each decision can be explained line by line.

### 6.4 Graphs and topic clusters

| Graph | Nodes | Edges | Density | Communities | Top PageRank |
|---|---|---|---|---|---|
| Citation (papers) | 2,690 | 5,734 | 0.001 | – | *Quantum theory, the Church–Turing principle and the universal quantum computer* |
| Member | 119 | 4,019 | 0.286 | 7 (Louvain) | `kavyakaur` |

The member graph leaves out members with no edges. Louvain finds 7 communities, close to the 6 schools.

Topic clusters, from Ward clustering of the 38 topics:

| Grouping | Silhouette | ARI vs schools |
|---|---|---|
| Schools as clusters (reference) | 0.075 | 1.000 |
| **Ward k = 8 (coarse)** | **0.099** | 0.530 |
| Ward k = 15 (fine) | 0.136 | 0.331 |

![Topic dendrogram](../../eval/results/figures/topic_dendrogram.png)

Both cuts are more compact than the school grouping. The coarse cut still agrees with the schools (ARI 0.53), so the clusters are interpretable but cross school lines where research does.

### 6.5 Recommendations

Time split: train up to 20-09-2026, validation to 18-10, test to 15-11. 90 test members, 268 held-out saves. Weights were tuned on 80 validation members.

| Method | Hit@10 | nDCG@10 | Coverage | ILD |
|---|---|---|---|---|
| Random | 0.011 | 0.002 | 0.288 | 0.929 |
| Global popularity (baseline) | 0.167 | 0.048 | 0.006 | 0.919 |
| Content | 0.122 | 0.028 | 0.179 | 0.442 |
| Item-item | 0.133 | 0.028 | 0.162 | 0.855 |
| Association rules (FP-Growth) | 0.211 | 0.060 | 0.048 | 0.918 |
| Social | 0.144 | 0.047 | 0.085 | 0.909 |
| Topic popularity | 0.456 | 0.150 | 0.069 | 0.821 |
| **Blend, production** | **0.522** | **0.166** | 0.083 | 0.783 |

![Recommendations](../../eval/results/figures/recs.png)

The tuned warm weights are content 1.0, item-item 0, rules 0.5, social 0.5, popularity 2.0. The blend beats every single scorer on Hit@10 and nDCG@10, and covers more of the catalogue than either popularity scorer. Topic popularity alone comes close because the generator draws saves Zipf-like within each member's topics (section 7). Item-item gets weight 0 on validation.

**Cold start.** History cut to the latest k saves for the same members:

| Saves | Blend Hit@10 | Global popularity Hit@10 |
|---|---|---|
| 0 | 0.443 | 0.143 |
| 1 | 0.514 | 0.143 |
| 3 | 0.543 | 0.143 |
| 5 | 0.557 | 0.143 |

With no saves at all, onboarding topics already give three times the hit rate of global popularity.

**Leave-one-out**: blend Hit@10 0.227, nDCG@10 0.126, against 0.055 / 0.032 for global popularity.

### 6.6 Trends: spikes and stream sketches

**Spike detection**, on 5 planted spikes over 38 topics. The signal is distinct members per topic-day.

| Method | Precision | Recall | Delay (days) | False alarms / month |
|---|---|---|---|---|
| Fixed threshold (baseline) | 0.056 | 1.000 | 2.0 | 15.2 |
| **z-score, production** | 0.167 | 1.000 | 2.0 | 4.5 |
| EWMA control chart | 0.300 | 1.000 | 2.0 | 2.5 |
| z-score on raw event counts | 0.034 | 1.000 | 0.8 | 25.3 |

![Spikes](../../eval/results/figures/spikes.png)

All three detectors find every planted spike. Counting distinct members instead of raw events cuts z-score false alarms from 25.3 to 4.5 a month, because one browsing session produces many same-topic events. EWMA has the fewest false alarms; the z-score stays in production because it explains simply ("today is k standard deviations above the last 28 days"), and the dashboard shows both.

**Stream sketches**, against exact counts:

| Sketch | Keys | Mean abs. error | Within ε·N | Memory | Exact memory |
|---|---|---|---|---|---|
| Count-Min 5×28 per topic-day (ε = 0.097) | 4,394 | 551.6 | 100% | 1.1 KB | 614 KB |
| Count-Min 5×272 per topic-day (ε = 0.01) | 4,394 | 42.0 | 100% | 10.9 KB | 614 KB |
| Count-Min 5×4352 per topic-day (ε = 0.0006) | 4,394 | 0.21 | 100% | 174 KB | 614 KB |
| Count-Min 5×272 per topic (ε = 0.01) | 38 | 0.0 | 100% | 10.9 KB | 4.8 KB |
| HyperLogLog p = 10 (distinct members per topic) | 38 | 2.1% rel. | – | 38.9 KB | 142 KB |

Every estimate stays within the Count-Min guarantee ε·N at every width. Error falls as the sketch grows, as the theory predicts. At this scale exact counting is still cheap; the sketches show how the trends job would scale to a stream too large to count.

### 6.7 Spam detection

8 planted spam accounts among 121 members. Test split for the threshold comparison; all members for the ablation.

| Method | Split | Precision | Recall | F1 | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|---|
| Rules (baseline) | test | 0.500 | 1.000 | 0.667 | 0.973 | 0.625 |
| **Isolation Forest (dev threshold 0.551)** | test | **1.000** | 0.750 | **0.857** | **0.991** | **0.917** |
| Rules (baseline) | all | 0.571 | 1.000 | 0.727 | 0.980 | 0.679 |
| **Isolation Forest, production (≥ 0.5)** | all | 0.571 | 1.000 | 0.727 | **0.995** | **0.958** |
| IForest without social features | all | 0.278 | 0.625 | 0.385 | 0.931 | 0.727 |

![Spam precision-recall](../../eval/results/figures/spam_pr.png)

The Isolation Forest ranks the planted accounts 1–7 and 12. Its PR-AUC (0.958) is well above the rules (0.679): it orders accounts better, which is what a moderation queue needs. At the production threshold both flag 14 accounts, all 8 spammers included; a person confirms or dismisses each flag. Dropping the social features (follow ratio, reciprocal upvotes) costs the most, because the vote ring is invisible without them. Each flag shows its top reasons, for example "90% of upvotes go to members who upvote back (typical 0%)".

### 6.8 Ask Delve (RAG)

30 test questions: 24 answerable from the library and 6 that are not.

| Configuration | Answered | Abstention correct | Cites expected paper | Citation precision | Faithfulness (1–3) | p50 latency |
|---|---|---|---|---|---|---|
| Gemini, no retrieval (baseline) | 30 | 0.900 | – | – | – | 2.6 s |
| **Gemini Flash-Lite + retrieval** | 30 | **1.000** | **1.000** | **1.000** | **3.00** | 3.4 s |
| Ollama llama3.2:3b + retrieval (offline fallback) | 30 | 1.000 | 0.667 | 0.833 | 2.55 | 31.7 s |
| Extractive (no LLM) | 30 | 1.000 | 1.000 | – | – | 0.1 s |

- **Retrieval** Recall@6 is 1.000 on test (0.975 over all questions). The questions paraphrase abstracts, so this is optimistic (section 7).
- **Abstention** at cosine 0.41, tuned on dev, gives balanced accuracy 1.000 on test. Without retrieval, Gemini answers library-less questions from its own knowledge.
- **Faithfulness** was graded on 20 sampled answers (`eval/datasets/rag_faithfulness.csv`): 3 = every claim supported by the cited passages, 1 = a major unsupported claim. Gemini scored 3 on all 9 of its rated answers. The local model averaged 2.55 over 11: one answer attributed the price gap of all lenders to FinTech lenders alone, and it cited the expected paper less often (0.667). Grades were made by Claude and should be spot-checked by a person.

### 6.9 Ingestion: incremental and idempotent

The runner splits the snapshot into a base 90% and a new 10%, on a scratch database and scratch buckets.

| Stage | Bronze objects | Records | New | Unchanged | Time | Papers |
|---|---|---|---|---|---|---|
| Base load (90%) | 71 | 3,012 | 2,752 | 260 | 82.7 s | 2,399 |
| **Incremental (new 10%)** | 9 | 361 | 357 | 4 | **11.2 s** | 2,673 |
| Replay, same night | 80 | 0 | 0 | 0 | 3.1 s | 2,673 |
| Full reprocess (forced) | 80 | 3,373 | 0 | 3,373 | 7.8 s | 2,673 |

- An incremental night processes only the 9 new objects, in 11.2 s against 82.7 s for the base load.
- A replay of the same night skips every object through the manifest: 0 records, 3.1 s.
- A forced reprocess of all 80 objects finds every record unchanged through the content hash and writes nothing.
- The corpus hash after the incremental run (`9cdeefcd…`) equals the hash of a one-shot seed, so incremental loading gives the same corpus.

---

## 7. Limitations

- **Synthetic members.** All member activity is generated. Its patterns (Zipf popularity within topics, school-centred interests) are assumptions. A method that matches the generator's assumptions will score well. The clearest case is topic popularity in recommendations (section 6.5): the generator draws saves exactly that way.
- **Small member graph.** 121 members and about 4,000 edges are enough to demonstrate PageRank and Louvain, but too few to say much about real community structure.
- **Sparse FP-Growth.** With 1,500 saves over 2,700 papers, few itemsets reach the minimum support. The rules scorer has the lowest catalogue coverage of all scorers.
- **Evaluation labels.** Search relevance comes from OpenAlex topic labels, which favour semantic matching. The RAG questions paraphrase abstracts, so retrieval recall is optimistic. Faithfulness grades were made by Claude (an AI assistant) and should be spot-checked by a person. The author-resolution rule was adjusted after inspecting misses on the planted set.
- **Free-tier LLM.** The Gemini free tier sometimes answers 503 "high demand", and the free tier's terms allow Google to use prompts to improve its products. That is acceptable for public abstracts only, which is the only thing Delve sends (section 8).
- **Incremental OpenAlex updates.** The free tier cannot filter by update date, so changes to old papers arrive only with a full re-seed.
- **Not built:** live federated search, cross-encoder reranking, shared-element page morphs, swipeable tabs, pull to refresh, search typeahead, post editing (posts can be deleted, not edited).

---

## 8. Deployment plan for Chanakya University

**Sign-in.** Replace email + password with the university's single sign-on (SAML or OpenID Connect through the campus identity provider). The role and school come from directory attributes. The JWT cookie session stays the same behind the SSO callback. Admin rights come from a directory group, never from self-registration.

**Replacing synthetic data.** Every synthetic row carries `is_synthetic = true`. Going live is two steps with no schema change:

1. Run `python -m delve.synth --clear`, which deletes the synthetic rows (real papers and real members are kept).
2. Run `make jobs` so recommendations, PageRank, trends and the warehouse rebuild from real activity only.

The planted ground truth then no longer applies. The evaluation would continue on labelled samples from moderators and real search logs.

**Hosting.** The Compose stack fits one campus VM (4 vCPU, 16 GB RAM) for a few thousand members:

- managed or dedicated Postgres with pgvector
- MinIO, or the university's S3-compatible storage
- the API behind the campus reverse proxy with TLS
- the worker as a single instance, so the nightly chain never runs twice

**Backups.**

- Postgres: nightly `pg_dump` plus WAL archiving for point-in-time recovery, kept 30 days.
- Bronze: versioned and replicated off the VM. It is the raw record everything else can be rebuilt from.
- Silver and gold are derived, so they need no backup: a re-run rebuilds them.
- Restore drill once a term.

**Privacy and the hosted-LLM policy.**

- Notes, collections, posts and member data are never sent to a hosted LLM. Only public paper abstracts are, and only when the member uses Ask Delve.
- For production, use a paid Gemini tier whose terms exclude training on prompts. Otherwise, set `LLM_PROVIDER_ORDER=ollama,extractive` on a campus GPU server.
- Event logs older than 12 months are aggregated into the warehouse and deleted from `events`.
- Add a member data export and account deletion (not built yet), with deletion cascading through saves, posts and events.

**Scaling.**

- **Search:** BM25 indexes live in memory, and pgvector's HNSW index serves dense search (approximate nearest-neighbour). Past about 100,000 papers, move BM25 to Postgres full-text search or a search server; HNSW scales to millions of vectors.
- **Trends:** the Count-Min Sketch and HyperLogLog let trend counting run on a stream in fixed memory instead of scanning `events`.
- **API:** the API is stateless apart from its indexes, so it can run as several replicas. The rate limiter would then move from process memory to Redis.

**Moderation workflow.**

1. Isolation Forest and the rules raise flags into the Moderation queue nightly. The post-rate limit and the duplicate-post check raise flags at once.
2. A moderator (admin role) reviews each flag with its reasons and the member's recent content.
3. Confirming hides the member's content; dismissing keeps it. Every decision records who made it and when.
4. Members whose content is hidden are notified and can appeal to a second moderator.
5. Confirmed and dismissed flags become labelled data for re-tuning the threshold each term.

---

## 9. Libraries and models

See [libraries.md](libraries.md) for every library, image and model: what it does here, and why it was chosen.
