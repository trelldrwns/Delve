::: {custom-style="Cover Org"}
Chanakya University, Bangalore
:::

::: {custom-style="Cover Text"}
School of Engineering · V Semester, B.Tech., 2026-27
:::

::: {custom-style="Cover Text"}
Summative Assessment: Mini-Project · Data Mining and Warehousing
:::

::: {custom-style="Cover Spacer"}
 
:::

::: {custom-style="Cover Title"}
Delve
:::

::: {custom-style="Cover Subtitle"}
A Research Commons for Chanakya University
:::

::: {custom-style="Cover Text"}
Project report submitted in response to the "Chanakya Research Commons" problem statement
:::

::: {custom-style="Cover Spacer"}
 
:::

::: {custom-style="Cover Label"}
Submitted by
:::

::: {custom-style="Cover Name"}
Abhilash N S Reddy
:::

::: {custom-style="Cover Text"}
Registration ID: 24UG00303
:::

::: {custom-style="Cover Text"}
Stream: Computer Science and Artificial Intelligence (CS & AI)
:::

::: {custom-style="Cover Spacer"}
 
:::

::: {custom-style="Cover Text"}
Date of submission: 28-11-2026
:::

::: pagebreak
:::

::: toc
:::

::: pagebreak
:::

# Abstract

Chanakya University has no shared place where its members can discuss research, find colleagues working on related problems, or see which papers others have already read. This project designs, builds and evaluates **Delve**, a mobile-first web platform that fills that gap. Members create profiles, follow people and topics, post and discuss research ideas, and save papers to a shared university library. A single search returns four panels: external papers, items in the Chanakya library, members who work in the area, and related discussions.

Behind the application sits a three-layer data platform. Raw responses from OpenAlex, arXiv, Semantic Scholar and ten RSS feeds are kept unchanged in object storage, transformed into typed Parquet tables, loaded into PostgreSQL with pgvector, and summarised in a DuckDB star schema for the admin dashboard. Course techniques are applied wherever they improve the platform: hybrid BM25 and vector search fused by reciprocal rank fusion, MinHash with LSH for near-duplicate papers, rule-based author entity resolution, PageRank on citation and member graphs, a blended recommender with FP-Growth association rules, z-score and EWMA spike detection, Count-Min and HyperLogLog sketches, Isolation Forest spam detection, Ward clustering of topics, and a retrieval-augmented research assistant that cites its sources.

Every intelligent feature runs inside the application and is measured against a baseline on held-out data. Weighted hybrid search raises nDCG@10 from 0.445 (BM25) to 0.637. Near-duplicate detection reaches F1 0.870 against 0.222 for exact title matching. The recommender reaches Hit@10 0.522 against 0.167 for global popularity. The research assistant abstains correctly on every unanswerable test question and, with Gemini, cites only passages that support its claims. The whole system runs offline on a laptop with one command, and `make eval` regenerates every number in this report.

::: pagebreak
:::

# 1. Introduction

## 1.1 Background

Knowledge about research at Chanakya University is scattered across personal folders, browser bookmarks and chat groups. A student starting on a topic cannot easily see that a faculty member has already read the key papers, or that another group is discussing the same question. The problem statement asks for a shared platform that brings members, discussions and literature together, and that uses the data it collects to make search, discovery and recommendation work well.

## 1.2 Problem statement

The brief asks for a web platform where members of the university can connect, post and discuss research ideas, save papers and articles to a shared library, and search any research topic in one place. For a given topic, a single view must return:

1. relevant papers and articles from external scholarly sources;
2. relevant items already saved in the Chanakya library;
3. university members who work in that area;
4. related posts and discussions on the platform.

Behind the application, the team designs its own data layer and applies ideas from the course wherever they make the platform better. Every intelligent feature must run inside the application and be evaluated with numbers, not only shown in a demonstration.

## 1.3 Objectives

The brief sets five objectives. Delve addresses each as follows.

| Objective in the brief | How Delve meets it |
|---|---|
| A working full-stack web application with accounts, profiles, posts, discussions and a shared library | React progressive web app and FastAPI back end, with roles, profiles, follows, posts, threaded replies, upvotes, collections and private notes |
| A data layer that brings external content and platform activity together, from raw ingestion to analysis-ready storage | Bronze, silver and gold lakehouse on MinIO and DuckDB, with an operational PostgreSQL database in between |
| An analytics view of research activity across the university | An eight-page admin dashboard on a star schema, with drill-down from university to school to topic to member |
| Intelligent features integrated into the running application | Search, de-duplication, entity resolution, PageRank, recommendations, trends, spam detection and question answering, all served by the live API and a nightly job chain |
| Quality measured against defined metrics and baselines | Eleven evaluation runners, each comparing the production method with a baseline on held-out data |

Table: Objectives from the problem statement and how they are met.

## 1.4 Guiding principles

The assessment gives equal weight to the web application, the data layer and the intelligent features (20% each), and 40% to the report, demonstration and viva. Every intelligent feature was therefore held to three conditions:

1. It runs inside the application, not only in a notebook.
2. It is measured against a baseline on held-out data.
3. It is simple enough to explain in a viva.

Where a simple method scored as well as a complex one, the simple method was kept.

## 1.5 Organisation of this report

Chapter 2 lists the requirements taken from the brief, together with the hardware and software needed to run the system. Chapter 3 describes the architecture, the data design and the method chosen for each feature, with the reason for each choice. Chapter 4 covers the implementation, testing and the user interface. Chapter 5 reports the evaluation results. Chapters 6 and 7 discuss limitations and a deployment plan for the university, and Chapter 8 concludes. The appendices list every library and model used, and the commands that reproduce the results.

# 2. System Requirements

## 2.1 Functional requirements

The brief defines nine subsystems. F1 to F4 collect data from members and external sources; F5 to F9 turn that data into answers. The table below lists each requirement and where Delve implements it.

| Subsystem | Requirements in the brief | Implementation in Delve |
|---|---|---|
| **F1** Accounts and profiles | Registration and login with roles (student, faculty, researcher, admin); profile with department, research interests and links; follow members and topics | Email sign-up with argon2id password hashing and JWT cookies; four roles; profiles with school, free-text interests, topic tags and links; onboarding that seeds interests; follows for members and topics |
| **F2** Posts and discussions | Posts with tags and attached papers; comments, replies and upvotes; a personal feed from follows and recommendations | Markdown posts with topic tags and library attachments; threaded replies; upvotes; a Home feed that mixes followed people, followed topics and recommended posts |
| **F3** Library | Save from search or by URL, DOI or arXiv ID; personal collections with private notes; a university-wide library with save counts | One-tap save, add-by-identifier, collections, private notes that never leave the owner, and a Chanakya library ranked by member save counts |
| **F4** External ingestion | Fetch metadata and abstracts from open sources and curated feeds; keep raw responses unchanged; scheduled, incremental refresh | Connectors for OpenAlex, arXiv, Semantic Scholar and 10 RSS feeds; raw bytes stored in a bronze bucket before parsing; per-source watermarks and a processed-object manifest |
| **F5** Unified search | One search box, four panels; keyword and semantic search; one record per paper with its sources listed | BM25 and pgvector retrieval fused by weighted reciprocal rank fusion in every panel; exact-identifier and MinHash/LSH de-duplication; source badges on each paper |
| **F6** Recommendations | Papers to read; members to connect with; "members who saved this also saved"; sensible results for new users | Five-scorer paper recommender; people recommender on shared interests and graph structure; "also saved" on every paper page; cold-start weights for members with no history |
| **F7** Trends and monitoring | Trending topics over a recent window; alerts when a topic spikes; spam and abnormal-activity flags | Distinct-member topic counts, z-score and EWMA spike alerts, Count-Min and HyperLogLog sketches, Isolation Forest flags reviewed by a moderator |
| **F8** Research assistant | Plain-language questions; answers grounded in retrieved papers and library items with citations; passages shown | "Ask Delve": retrieval over abstract chunks, cited answers with clickable passages, abstention when the library cannot answer, and an offline fallback chain |
| **F9** Analytics dashboard | Topics by department over time; cross-department collaboration; most saved and discussed papers; drill-down university to member | Admin dashboard on a DuckDB star schema with heatmaps, a collaboration matrix, a community map, popularity tables and drill-down |

Table: Functional requirements from the brief and their implementation.

## 2.2 Data requirements

The brief suggests minimum sizes for the seed corpus and the synthetic university. The delivered data exceeds each of them.

| Item | Minimum in the brief | Delivered |
|---|---|---|
| Paper records with abstracts | 500 | 2,626 (of 2,690 papers) |
| Citation links | where the source provides them | 5,734 in-corpus citation edges |
| Members | 50 | 121 |
| Departments | 6 | 6 schools, 38 research topics |
| Posts and comments | 2,000 | 906 posts and 2,064 comments (2,970) |
| Save, view and search events | 10,000 over at least 6 months | 27,230 events over 183 days |
| Follow links between members | required | 825 |
| Planted ground truth | recommended | 80 duplicate papers, 100 author variants, 15 homonym traps, 8 spam accounts, 5 topic spikes |

Table: Data requirements and delivered volumes.

The six schools are Engineering; Management Sciences; Law, Governance and Public Policy; Biosciences; Natural Sciences and Mathematics; and Arts, Humanities and Social Sciences. As the brief requires, synthetic rows live in the same tables as real ones, marked `is_synthetic = true`, so they can be replaced at deployment without a schema change.

## 2.3 Non-functional requirements

| Requirement | Source | How it is met |
|---|---|---|
| All code in one Git repository with a README for setup, architecture and reproduction | Brief | One repository; the README covers setup, demo accounts, architecture and how to regenerate every result |
| Configuration through environment files; no secrets committed | Brief | Settings load from `.env`, which is git-ignored; `.env.example` holds placeholders; a pre-commit hook scans for secrets |
| Runs on a laptop with free and open-source software | Brief | Docker Compose starts every service with `make up`; all components are open source |
| Every library and model explained in the report | Brief | Appendix A |
| Works fully offline | Project rule | The seed corpus loads from a committed snapshot; the research assistant falls back to a local model and then to an extractive mode |
| Private data never reaches a hosted model | Project rule | Only public abstracts are sent to Gemini; notes, collections and posts never are |
| Reproducible evaluation | Project rule | Fixed seed 42 everywhere; `make reset-demo` and `make eval` regenerate every number |
| Accessible, phone-first interface | Project rule | WCAG AA contrast; an automated axe-core sweep of 17 pages in light and dark themes reports 0 violations; reduced-motion respected |

Table: Non-functional requirements.

## 2.4 Hardware and software requirements

| Category | Requirement |
|---|---|
| Processor | Any modern 64-bit CPU (x86-64 or ARM64); no GPU is required |
| Memory | 8 GB RAM minimum; 16 GB to run the optional local language model |
| Storage | About 8 GB free for images, the embedding model and the database |
| Operating system | Linux, macOS or Windows with Docker Desktop |
| Software | Docker with Compose v2, GNU Make, Git, and a modern web browser |
| Optional | A free Gemini API key (hosted answers); Ollama with `llama3.2:3b` (local answers) |

Table: Hardware and software needed to run Delve.

## 2.5 Technology stack

| Layer | Choice |
|---|---|
| Front end | React 19, TypeScript (strict), Vite, TanStack Query, Tailwind CSS, installable PWA |
| Back-end API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| App database | PostgreSQL 17 with pgvector (HNSW indexes) |
| Object storage | MinIO (bronze and silver buckets) |
| Analytics engine | DuckDB over Parquet (gold layer) |
| Scheduling | APScheduler in a dedicated worker container |
| Mining | NetworkX, scikit-learn, SciPy, datasketch, mlxtend, bm25s, rapidfuzz |
| Embeddings | sentence-transformers with `all-MiniLM-L6-v2` (384 dimensions, CPU) |
| Language models | Gemini Flash-Lite (hosted, optional), `llama3.2:3b` through Ollama (local) |
| Packaging | Docker Compose, driven by a Makefile |

Table: Technology stack.

# 3. Methodology and Design

## 3.1 Approach

The project followed a phased plan: infrastructure, ingestion, the synthetic university, the core application, search, recommendations, trends and spam, the research assistant, the warehouse and dashboard, and finally evaluation. Each phase ended with passing tests and a commit, so the system was always runnable.

Three rules shaped every measured feature:

1. **Tune on dev, report on test.** Each component has a dev (or validation) split for choosing settings and a separate test split for reporting.
2. **Always compare with a baseline.** Every method is compared with the simplest reasonable alternative, such as BM25 alone, exact title matching or global popularity.
3. **Respect a noise floor.** A setting changes only if it improves the dev metric by at least 0.005. Below that, the simpler setting stays.

The evaluation code reads the constants that the running application actually uses, and records whether they match the tuned values, so the reported numbers describe the deployed system rather than a notebook variant.

## 3.2 System architecture

Delve runs as six Docker services:

| Service | Role |
|---|---|
| `db` | PostgreSQL 17 with pgvector: relational data and vector search in one database |
| `minio` | S3-compatible object store for the bronze (raw) and silver (Parquet) layers |
| `api` | FastAPI REST and server-sent-events API; holds the BM25 indexes in memory; reads the warehouse |
| `worker` | APScheduler; runs the nightly ingestion and job chain at 02:00 IST |
| `web` | nginx; serves the built single-page app and proxies `/api` |
| `ollama` (optional) | Local language model used as the research assistant's fallback |

Table: Services in the Docker Compose stack.

```mermaid
%% name: architecture
flowchart TB
  subgraph Client["Phone or desktop browser"]
    PWA["React PWA"]
  end
  PWA -- "/api, SSE" --> WEB["web: nginx"]
  WEB --> API["api: FastAPI<br/>BM25 in memory"]
  API -- "SQL + pgvector" --> PG[("db: Postgres 17<br/>+ pgvector")]
  API -- "read-only" --> GOLD[("gold: DuckDB<br/>star schema")]
  API --> CHAIN{"Ask Delve<br/>provider chain"}
  CHAIN --> GEM["Gemini Flash-Lite"]
  CHAIN --> OLL["Ollama llama3.2:3b"]
  CHAIN --> EXT["extractive"]
  WORKER["worker: APScheduler<br/>nightly 02:00 IST"] -- "polite fetch" --> SRC["OpenAlex · arXiv ·<br/>Semantic Scholar · RSS"]
  WORKER -- "raw bytes" --> BRONZE[("minio: bronze")]
  BRONZE -- "parse" --> SILVER[("minio: silver<br/>Parquet")]
  SILVER -- "load" --> PG
  PG -- "activity export" --> SILVER
  SILVER -- "httpfs" --> GOLD
```

![System architecture of Delve.](img/diag_architecture.png){width=100%}

Each night the worker runs one chain of jobs. The order matters: spam detection runs before PageRank because PageRank down-weights flagged accounts; recommendations read PageRank; and the warehouse is rebuilt last so the dashboard sees every other job's output. Each job records its duration and outcome, which the admin Pipeline page displays.

```mermaid
%% name: nightly_chain
flowchart TB
  subgraph R1[" "]
    direction LR
    I["1 ingest<br/>(incremental)"] --> E["2 embeddings"] --> D["3 dedup<br/>MinHash + LSH"]
  end
  subgraph R2[" "]
    direction LR
    A["4 authors<br/>entity resolution"] --> S["5 spam<br/>Isolation Forest"] --> P["6 PageRank<br/>2 graphs"]
  end
  subgraph R3[" "]
    direction LR
    R["7 recommendations"] --> T["8 trends + spikes"] --> W["9 warehouse<br/>silver export, gold"]
  end
  R1 --> R2 --> R3
```

![The nightly job chain, in run order.](img/diag_nightly_chain.png){width=85%}

## 3.3 Data design

### Operational database

The application database has 34 tables in six groups: people and graph (schools, users, topics, follows), papers and library (canonical papers, their source records, authors and aliases, citations, collections, saves), social content (posts, comments, votes, notifications), an activity log (`events`), intelligence outputs (RAG chunks, caches, trend alerts, flags, recommendation caches) and pipeline bookkeeping (watermarks, run logs, the processed-object manifest).

```mermaid
%% name: er_people
erDiagram
  SCHOOLS ||--o{ USERS : "belongs to"
  SCHOOLS ||--o{ TOPICS : "owns"
  USERS ||--o{ FOLLOWS_USER : "follows"
  USERS ||--o{ POSTS : "writes"
  POSTS ||--o{ COMMENTS : "has"
  POSTS ||--o{ POST_TOPICS : "tagged"
  TOPICS ||--o{ POST_TOPICS : ""
  USERS ||--o{ EVENTS : "generates"
  USERS ||--o{ FLAGS : "flagged"
```

![Core entities: people, topics and social content.](img/diag_er_people.png){width=80%}

```mermaid
%% name: er_papers
erDiagram
  USERS ||--o{ SAVES : "saves"
  USERS ||--o{ COLLECTIONS : "owns"
  COLLECTIONS |o--o{ SAVES : "files"
  PAPERS ||--o{ SAVES : ""
  PAPERS ||--|{ PAPER_SOURCES : "seen in"
  PAPERS ||--o{ PAPER_AUTHORS : ""
  AUTHORS ||--o{ PAPER_AUTHORS : "wrote"
  PAPERS ||--o{ CITATIONS : "cites"
  PAPERS ||--o{ RAG_CHUNKS : "chunked into"
```

![Core entities: papers, library and authors.](img/diag_er_papers.png){width=90%}

Four design decisions matter most:

- **One paper, many sources.** `papers` holds the canonical record and `paper_sources` holds one row per source record, with its bronze key and a content hash. This is how a paper found in OpenAlex, arXiv and Semantic Scholar appears once, with all its sources listed. A merged duplicate keeps its row, marked as merged into the keeper.
- **Private notes stay private.** A note lives on the owner's save. It is returned only to that member, never to search, other members or a language model.
- **Vectors beside the data.** Papers, RAG chunks, posts, comments, member interests and topics carry 384-dimension embeddings with HNSW cosine indexes, so relational filters and vector search run in one query.
- **The event log is the backbone.** The application writes every view, save, search, click, post, reply, upvote, follow and question to `events`, exactly as the synthetic generator does. Recommendations, trends, spam detection and the warehouse therefore treat real and synthetic activity alike.

### Medallion lakehouse

| Layer | Location | Contents |
|---|---|---|
| Bronze | MinIO, `bronze/{source}/{yyyy}/{mm}/{dd}/{run}/` | Raw API responses, byte for byte, written before parsing, with a metadata sidecar (URL, parameters, status, fetch time; keys removed) |
| Silver | MinIO, Parquet with explicit schemas | Typed, normalised works, authorships, references and articles; a nightly export of member activity without notes, post text or emails |
| Gold | DuckDB file plus Parquet copies | The star schema below, read by the admin dashboard |

Table: The three storage layers.

Bronze allows any day's data to be re-parsed after a parser fix without calling the source again, and it is what the committed offline snapshot is made of. Silver is the clean layer that both the application database and the warehouse read. Gold is shaped for analytics rather than for the application.

### Gold star schema

The warehouse has five dimensions (date, user, school, topic, paper), four facts (events, saves, posts, member-to-member interactions) and one bridge table linking posts to the papers they attach. `fact_interaction` stores one row per reply, upvote, follow or co-save between two members, together with both members' schools, which powers the cross-school collaboration views. Each fact carries a single primary topic, so the schema stays single-valued. Topic dimensions carry two levels of a hierarchical clustering, which gives the dashboard a topic hierarchy. The warehouse is rebuilt into a side file and swapped in atomically, so a reader never sees a half-built state.

```mermaid
%% name: star_schema
erDiagram
  direction LR
  DIM_DATE ||--o{ FACT_EVENT : ""
  DIM_DATE ||--o{ FACT_SAVE : ""
  DIM_DATE ||--o{ FACT_POST : ""
  DIM_DATE ||--o{ FACT_INTERACTION : ""
  DIM_USER ||--o{ FACT_EVENT : "actor"
  DIM_USER ||--o{ FACT_SAVE : ""
  DIM_USER ||--o{ FACT_POST : "author"
  DIM_USER ||--o{ FACT_INTERACTION : "actor / target"
  DIM_SCHOOL ||--o{ DIM_USER : ""
  DIM_TOPIC ||--o{ FACT_EVENT : ""
  DIM_TOPIC ||--o{ FACT_SAVE : ""
  DIM_TOPIC ||--o{ FACT_POST : ""
  DIM_PAPER ||--o{ FACT_SAVE : ""
  FACT_POST ||--o{ BRIDGE_POST_PAPER : ""
  DIM_PAPER ||--o{ BRIDGE_POST_PAPER : ""
  DIM_USER { uuid user_id PK  text role  uuid school_id  int community_id  float pagerank }
  DIM_TOPIC { uuid topic_id PK  text name  uuid school_id  int cluster_l1  int cluster_l2 }
  DIM_PAPER { uuid paper_id PK  int year  text venue  int source_count }
  FACT_EVENT { bigint event_id PK  date date_key  uuid user_id  uuid topic_id  text type }
  FACT_SAVE { uuid save_id PK  date date_key  uuid user_id  uuid paper_id  uuid topic_id }
  FACT_POST { uuid post_id PK  date date_key  uuid author_id  int comment_count  int upvote_count }
  FACT_INTERACTION { date date_key  uuid actor_id  uuid target_id  uuid actor_school_id  uuid target_school_id  text kind }
```

![Gold layer star schema.](img/diag_star_schema.png){width=100%}

## 3.4 Data acquisition and the synthetic university

### External sources

| Source | What is taken | Politeness |
|---|---|---|
| OpenAlex | Works per topic (abstract required) and a one-hop expansion: the 800 works the corpus cites most but does not hold | Free API key; contact address in the User-Agent |
| arXiv | Recent papers in the engineering and science categories | One request every 5 seconds; a category that keeps returning 429 is retried the next night |
| Semantic Scholar | Batch enrichment: external identifiers and citation counts | Long back-off on 429 |
| RSS | 10 curated research and university news feeds | Headline and a summary clipped to 600 characters; never the full article |

Table: External sources and how they are fetched.

All connectors share a per-source rate limiter, retries with exponential back-off and jitter, and a redaction step that keeps API keys out of storage and logs.

### ELT pipeline

1. **Extract.** Each raw response is written to bronze before it is parsed.
2. **Transform.** One bronze object is parsed into typed Parquet in silver. OpenAlex abstracts are rebuilt from their inverted index, DOIs and arXiv identifiers are normalised, and RSS HTML is stripped.
3. **Load.** Source records are upserted and matched to canonical papers by exact identifier. Fields merge by source priority (OpenAlex, then Semantic Scholar, then arXiv, then RSS): a richer source overwrites a field and a poorer one only fills gaps.
4. **Corpus passes.** Near-duplicate merge, citation edges, embeddings and RAG chunks for new or changed papers only, topic assignment and author resolution.

**Incremental and idempotent refresh.** Each source keeps a watermark, which advances only after a successful run. A manifest records every processed bronze object, so a re-run skips what it has already loaded. A content hash on each source record means that even a forced reprocess finds every record unchanged and writes nothing. Section 5.9 measures both properties.

**Offline snapshot.** The first live pull (23-11-2026) produced 2,690 papers. Its 160 bronze responses are committed as one archive with a SHA-256 manifest, and `make seed` replays it through the same pipeline with no network and no API keys, reproducing the live corpus hash.

### Synthetic university with planted ground truth

A seeded generator (`make synth`, seed 42) creates the university in the same tables as real data. It produces 121 members (81 students, 25 faculty, 13 researchers including 8 spam accounts, 2 admins and 1 cold-start student), follow links built by preferential attachment within schools, and six months of activity with weekday peaks, weekend dips and an examination-period lull. Paper popularity is Zipf-like within each topic, and posts are built from topic phrase banks and real abstract snippets, so they are searchable and on topic.

![Synthetic activity by school.](../docs/report/figures/synth_activity_by_school.png){width=85%}

![Synthetic activity by week, showing the weekly cycle and the examination lull.](../docs/report/figures/synth_activity_by_week.png){width=85%}

The generator also plants known answers for evaluation and records them in `ground_truth/`:

| File | Planted cases |
|---|---|
| `duplicates.csv` | 80 duplicate records of real papers: changed case and punctuation, dropped or added subtitles, preprint-style titles, missing DOIs |
| `author_variants.csv` | 100 name variants of real authors ("A. Kumar", "Kumar, Anil", accents) and 15 homonym traps: a different person with a real author's exact name |
| `spam_accounts.csv` | 8 accounts in four behaviours: link spam, duplicate cross-posting, a three-account vote ring and burst posting |
| `spikes.csv` | 5 topic spikes, on weekdays and weekends, including one gradual ramp |

Table: Planted ground truth.

![Planted topic spikes in the synthetic activity.](../docs/report/figures/synth_spikes.png){width=85%}

## 3.5 Methods for each feature, and why

### Unified search (F5)

Each of the four panels runs two retrievers and fuses their rankings:

- **BM25** over title and abstract (papers), body (posts) or name, biography and interests (people), with English stop-words and Snowball stemming.
- **Dense retrieval**: the query is embedded with MiniLM and matched by cosine similarity on the HNSW index.
- **Weighted reciprocal rank fusion**: `score = Σ wᵢ / (60 + rankᵢ)`, with the dense list weighted w = 8, a value tuned on the dev queries.
- **PageRank and a save-count prior** as small additive boosts, adopted only if they raise dev nDCG@10 by at least 0.005.

A DOI or arXiv identifier in the query short-circuits to an exact lookup. Every result carries a score breakdown, shown as "Why this result?" in demo mode.

*Why this method.* BM25 is strong on names, acronyms and rare terms, while dense vectors capture paraphrase and topic-level meaning. Reciprocal rank fusion combines ranked lists without calibrating their incomparable scores. Plain fusion lost to dense retrieval on the topical test queries, so the dense list was weighted rather than BM25 being dropped, because BM25 still adds recall at depth. The BM25 indexes live in the API process and rebuild within 15 seconds of a change, so no separate search server is needed.

### De-duplication (F5)

1. Exact identifiers at load time (DOI, arXiv, OpenAlex and Semantic Scholar IDs).
2. Near-duplicates: word 3-gram shingles of the title and the first 300 abstract characters, MinHash with 128 permutations, and LSH with 14 bands of 9 rows, which targets a Jaccard similarity of 0.7.
3. Verification of each candidate pair: similar titles, no conflicting numbers ("Cancer statistics, 2019" against "2018"), years within one, and a shared author surname.

*Why this method.* MinHash with LSH finds similar pairs without comparing all n² pairs, and its threshold has a direct meaning: estimated Jaccard similarity. The verification rules come from observed failures, since numbered annual reports and series titles look identical as shingles.

### Author entity resolution (F5)

About 14,000 author mentions are blocked on surname and first initial. Inside a block, shared hard identifiers (OpenAlex, Semantic Scholar, ORCID) decide when present. Otherwise a threshold rule requires compatible given names, Jaro-Winkler similarity of at least 0.85, and context: a shared co-author or similar paper embeddings. Union-find merges matching pairs into people but never joins clusters with conflicting identifiers. A logistic regression on the same features serves as a comparison.

*Why this method.* Name similarity alone cannot separate two different people with the same name, which is exactly what the homonym traps test. Context can. The rule can be explained line by line.

### PageRank on two graphs

PageRank runs on the citation graph (2,690 papers) and on a weighted member graph whose edges are follows, replies, upvotes and co-saves. Louvain community detection on the member graph feeds people recommendations and the admin community map. Members with an open spam flag have their outgoing edges down-weighted and confirmed spammers are removed, so a vote ring cannot raise its own score.

*Why this method.* PageRank is the standard link-analysis method from the course and has a clear meaning: importance passed along edges. Both graphs are small enough for NetworkX to compute in well under a second.

### Recommendations (F6)

Five scorers are scaled to [0, 1] per member and blended:

| Scorer | Idea |
|---|---|
| Content | Cosine between a member profile vector (interests and recency-weighted saves) and each paper |
| Item-item | Collaborative filtering on the member × paper save matrix |
| Rules | FP-Growth association rules over save baskets (support ≥ 3 baskets, lift > 1) |
| Social | Followed members who saved the paper |
| Popularity | Recency-decayed save count and PageRank, discounted outside the member's topics |

Table: Recommendation scorers.

Warm members use weights tuned on a validation window by grid search. Members with no saves use fixed cold-start weights (content from onboarding topics 0.4, popularity 0.6), which slide linearly to the warm weights over the first three saves. Each recommendation shows its strongest reason, such as "Because you saved…" or "Popular in Genomics". People recommendations combine interest similarity, shared topics, friends of friends, the same Louvain community and the same school.

*Why this method.* Each scorer captures a different signal and each is a course method: content-based filtering, collaborative filtering and association rules. The blend lets the evaluation show which signal carries weight, and the cold-start rule follows the standard practice of relying on popularity and declared interests until a member has history.

### Trends, spikes, sketches and spam (F7)

**Trends.** For each topic and day, Delve counts the distinct members who posted, saved, searched, viewed or clicked on that topic. Counting members rather than raw events stops one busy session, or one account, from faking a trend. The trending score compares the last seven days with a 28-day baseline.

**Spike detection.** Counts are first divided by a university-wide weekday index to remove the weekly cycle. Two detectors run on a rolling 28-day baseline: a z-score alert at three standard deviations, and an EWMA control chart (λ = 0.3, L = 3). A fixed threshold is the baseline. Alerts notify the topic's followers.

**Stream sketches.** A Count-Min Sketch, implemented in the project, estimates topic-day counts in fixed memory, and a HyperLogLog estimates distinct members. Both are measured against exact counts, to show how the trends job would scale to a stream too large to count exactly.

**Spam detection.** Eleven account features in four groups (rate, content, social and profile), such as posts per day, the busiest 24 hours, the share of posts with links, the near-duplicate rate and vote reciprocity, feed an Isolation Forest with 300 trees. It flags accounts scoring at least 0.5, the boundary from the original paper rather than a tuned value. A rules baseline flags obvious bursts, link spam and copy-posting. A flag only enters the moderation queue; a person decides.

*Why these methods.* Spam has very few labelled examples, so an unsupervised anomaly detector fits better than a classifier, and its scores can be explained through the feature values. The z-score is easy to explain, and EWMA catches gradual ramps with fewer false alarms.

### Research assistant: Ask Delve (F8)

```mermaid
%% name: rag_flow
flowchart TB
  subgraph R1[" "]
    direction LR
    Q["question"] --> RET["retrieve 6 passages<br/>BM25 + pgvector"] --> ABS{"best cosine<br/>≥ 0.41?"}
    ABS -- no --> NO["abstain:<br/>not in the library"]
  end
  subgraph R2[" "]
    direction LR
    G["Gemini Flash-Lite"] -- "error / slow" --> O["Ollama llama3.2:3b"] -- "error / slow" --> X["extractive"]
    X --> V["citation validator"] --> A["streamed answer<br/>with citation chips"]
  end
  R1 -- "yes" --> R2
```

![Ask Delve: retrieval, abstention and the provider chain.](img/diag_rag_flow.png){width=100%}

A question is answered from the six best passages, retrieved with the same hybrid search as the Papers panel. If the best passage is not similar enough (cosine below 0.41, tuned on 20 dev questions), the assistant says the library cannot answer instead of guessing. Otherwise the model is told to answer only from the numbered passages and to cite them as [n]. Any citation that does not match a passage is removed, so the interface never shows a citation without its passage. If Gemini fails, the local model takes over, and if that fails an extractive mode returns the best sentences with valid citations. Answers are cached, and every question is logged with its provider and latency.

*Why this method.* Retrieval-augmented generation keeps answers grounded in the library and makes every claim checkable through its citation. The three-step chain satisfies the requirement that the application runs fully offline. Only public abstracts are ever sent to the hosted model.

### Warehouse and institutional analytics (F9)

The admin dashboard has eight pages: Overview (KPIs and drill-down), Topics (topics by school heatmap and topic clusters), Collaboration (cross-school matrix and community map), Library (most saved and most discussed papers), Trends and alerts, Moderation, Pipeline health, and Evaluation. Topic clusters come from Ward hierarchical clustering of topic centroids, with the coarse and fine cuts chosen by silhouette score.

*Why this method.* Ward linkage merges the clusters whose union adds the least variance, which gives compact groups and a dendrogram that is easy to read. Silhouette is the standard internal measure when no labels exist.

# 4. Implementation

## 4.1 Repository and build

The repository holds the back end (`backend/delve/`, organised by feature: `api`, `ingest`, `search`, `dedup`, `recs`, `trends`, `spam`, `rag`, `warehouse`, `eval`), the front end (`frontend/src/`), configuration (`config/`), the committed seed snapshot, the planted ground truth and the evaluation datasets and results. A Makefile wraps every common task:

| Command | Purpose |
|---|---|
| `make up` | Start the stack and wait until every service is healthy |
| `make reset-demo` | Rebuild a clean demo database: migrate, seed, synthesise, run all jobs |
| `make seed` | Load the seed corpus from the committed snapshot, offline |
| `make synth` | Generate the synthetic university and its ground truth |
| `make jobs` | Run the nightly job chain once |
| `make eval` | Run every evaluation and regenerate the results and figures |
| `make test` | Back-end tests, linting, type checks and formatting checks |

Table: Main commands.

## 4.2 Back end

The FastAPI application exposes REST endpoints for accounts, profiles, posts, the library, search, recommendations, notifications and the admin dashboard, and a server-sent-events endpoint that streams research-assistant answers token by token. Authentication uses argon2id password hashes and short-lived JWT access tokens with refresh tokens in HTTP-only cookies. Role checks guard every admin route. Errors are returned in one consistent JSON shape, and logs are structured JSON.

The ingestion connectors, the transformation to Parquet and the loader are separate modules, so each stage can be re-run on its own. The intelligent features run in two places: search, the research assistant and online recommendations run inside the API, while de-duplication, entity resolution, spam scoring, PageRank, batch recommendations, trends and the warehouse build run in the nightly chain.

## 4.3 Front end

The front end is a React 19 single-page application in strict TypeScript. Server state lives in TanStack Query, and the API client is generated from FastAPI's OpenAPI schema, so front-end types always match the API. Navigation is a floating dock whose search button expands into a full-width search bar. The interface is designed for phones first and works fully on desktops. It installs as a progressive web app, caches its shell for offline use and shows a banner when the network drops. Colours come from design tokens (no component uses a raw colour value, which a lint rule enforces), every text colour meets WCAG AA contrast, and all animation respects the reduced-motion setting.


## 4.4 Testing and quality assurance

- **Automated tests.** 106 pytest tests run against a real PostgreSQL and MinIO, covering ingestion (with recorded API fixtures), de-duplication, entity resolution, search, recommendations, trends, sketches, spam, the research assistant's chain and citation validation, privacy rules and the API.
- **Static checks.** Ruff for Python linting and formatting; TypeScript in strict mode, ESLint and Prettier for the front end. `make test` runs all of them, and a pre-commit hook also scans for secrets.
- **Accessibility.** An automated axe-core sweep of 17 pages in light and dark themes reports 0 violations.
- **Reproducibility.** Every random process uses seed 42. A clean `make reset-demo` followed by `make eval` regenerates every number in Chapter 5; each result block records its git commit, corpus hash, seed and timestamp.

::: needs-images
## 4.5 User interface

![Home feed on a phone.](img/app_home.png){width=32%} ![Unified search: four panels for one query.](img/app_search.png){width=32%} ![The library with recommendations and collections.](img/app_library.png){width=32%}

*Phone views: the home feed (left), unified search with four panels (centre) and the library (right).*

![Admin dashboard: overview and drill-down.](img/admin_overview.png){width=100%}

![Admin dashboard: cross-school collaboration and the member community map.](img/admin_collab.png){width=100%}

![Admin dashboard: trends and spike alerts.](img/admin_trends.png){width=100%}

![Admin dashboard: moderation queue with the reasons for each flag.](img/admin_moderation.png){width=100%}
:::

# 5. Evaluation and Results

## 5.1 Set-up

All results come from `make eval` on a clean demo database built from the committed snapshot (2,690 papers, 5,734 citation edges). Settings are tuned on dev or validation splits and reported on separate test splits. The search, recommendation and research-assistant evaluators confirm that the production constants equal the tuned values.

## 5.2 Unified search

Thirty test queries were used for the Papers panel and 29 for the Library panel, with relevance labels derived from OpenAlex topic labels.

| Panel | Method | nDCG@10 | MRR | Recall@10 | Recall@50 |
|---|---|---|---|---|---|
| Papers | BM25 only (baseline) | 0.445 | 0.631 | 0.302 | 0.747 |
| Papers | Dense only | 0.652 | 0.867 | 0.446 | 0.849 |
| Papers | Hybrid, plain RRF | 0.554 | 0.719 | 0.392 | 0.865 |
| Papers | **Hybrid, weighted RRF (w = 8), production** | **0.637** | 0.850 | 0.433 | **0.870** |
| Papers | + PageRank (λ = 0.005) | 0.632 | 0.817 | 0.436 | 0.869 |
| Library | BM25 only (baseline) | 0.538 | 0.635 | 0.619 | 0.873 |
| Library | Dense only | 0.717 | 0.837 | 0.765 | 0.977 |
| Library | Hybrid (w = 8) | 0.710 | 0.805 | 0.779 | 0.977 |
| Library | **Tuned: PageRank λ = 0.001, save prior μ = 0.01, production** | 0.693 | 0.782 | 0.766 | 0.977 |

Table: Search quality on the test queries.

![Search ablation: each component's effect on nDCG@10.](../eval/results/figures/search_ablation.png){width=85%}

Weighted fusion lifts nDCG@10 from 0.445 with BM25 alone to 0.637, and gives the best Recall@50 (0.870), because BM25 finds relevant papers the dense model misses. Dense retrieval alone scores slightly higher on nDCG@10, which reflects the topical nature of the labels (Chapter 6). PageRank did not improve Papers search on dev, so its weight there is zero. In the Library panel, the PageRank and save-count boosts improved dev nDCG@10 by 0.0105 and were adopted; on the 29 test queries they score slightly lower, a gap within the noise of so few queries. The dev choice is kept and the test number is reported as measured. All four panels respond in 44 ms at the median and 50 ms at the 95th percentile.

## 5.3 De-duplication and author entity resolution

| Method | Precision | Recall | F1 |
|---|---|---|---|
| Exact normalised title (baseline) | 0.148 | 0.449 | 0.222 |
| MinHash + LSH, no verification (J ≥ 0.7) | 0.673 | 0.986 | 0.800 |
| **MinHash + LSH + verification, production (J ≥ 0.7)** | **0.788** | **0.971** | **0.870** |
| MinHash + LSH + verification (J ≥ 0.8) | 0.817 | 0.971 | 0.887 |

Table: Near-duplicate detection on the 80 planted duplicates.

![Precision and recall of duplicate detection across thresholds.](../eval/results/figures/dedup_pr.png){width=80%}

The verification rules cut candidate pairs from 101 to 85 and raise precision from 0.673 to 0.788 at the cost of one true pair. A threshold of 0.8 would add 0.017 F1 on this set; it is reported, but the production threshold is not moved on test labels.

| Method | Precision | Recall | F1 | Homonym traps kept apart |
|---|---|---|---|---|
| Exact normalised name (baseline) | 0.750 | 0.600 | 0.667 | 0 of 15 |
| **Threshold rule, production** | **1.000** | 0.871 | 0.931 | **15 of 15** |
| Logistic regression | 1.000 | 0.986 | 0.993 | 15 of 15 |

Table: Author entity resolution on 100 planted variants and 15 homonym traps.

The exact-name baseline merges every homonym trap; the rule keeps all fifteen apart. The rule was adjusted after inspecting misses on this planted set, so its score is optimistic. The logistic regression scores higher, which confirms that the features carry the signal; the rule is kept because each decision can be explained.

## 5.4 Graphs and topic clusters

| Graph | Nodes | Edges | Density | Communities | Highest PageRank |
|---|---|---|---|---|---|
| Citation (papers) | 2,690 | 5,734 | 0.001 | – | *Quantum theory, the Church–Turing principle and the universal quantum computer* |
| Member | 119 | 4,019 | 0.286 | 7 (Louvain) | `kavyakaur` (synthetic member) |

Table: The two PageRank graphs.

Louvain finds seven member communities, close to the six schools; members with no edges are left out of the member graph.

| Grouping | Silhouette | Adjusted Rand index vs schools |
|---|---|---|
| Schools as clusters (reference) | 0.075 | 1.000 |
| **Ward, k = 8 (coarse)** | **0.099** | 0.530 |
| Ward, k = 15 (fine) | 0.136 | 0.331 |

Table: Ward clustering of the 38 research topics.

![Dendrogram of the research topics.](../eval/results/figures/topic_dendrogram.png){width=90%}

Both cuts are more compact than the school grouping, and the coarse cut still agrees substantially with the schools, so the clusters are interpretable while crossing school lines where research does.

## 5.5 Recommendations

The data was split in time: training up to 20-09-2026, validation to 18-10-2026 and test to 15-11-2026. The test set has 90 members and 268 held-out saves.

| Method | Hit@10 | nDCG@10 | Coverage | Intra-list diversity |
|---|---|---|---|---|
| Random | 0.011 | 0.002 | 0.288 | 0.929 |
| Global popularity (baseline) | 0.167 | 0.048 | 0.006 | 0.919 |
| Content | 0.122 | 0.028 | 0.179 | 0.442 |
| Item-item | 0.133 | 0.028 | 0.162 | 0.855 |
| Association rules (FP-Growth) | 0.211 | 0.060 | 0.048 | 0.918 |
| Social | 0.144 | 0.047 | 0.085 | 0.909 |
| Topic popularity | 0.456 | 0.150 | 0.069 | 0.821 |
| **Blend, production** | **0.522** | **0.166** | 0.083 | 0.783 |

Table: Paper recommendations on the test window.

![Recommendation results by method, and the cold-start curve.](../eval/results/figures/recs.png){width=90%}

The blend outperforms every single scorer on Hit@10 and nDCG@10, and triples the hit rate of global popularity while covering far more of the catalogue. Topic popularity alone comes close because the generator draws saves in exactly that pattern (Chapter 6). For new members, the blend reaches Hit@10 0.443 with no saves at all, rising to 0.514, 0.543 and 0.557 after one, three and five saves, against 0.143 for global popularity at every stage. In a leave-one-out test the blend reaches Hit@10 0.227 against 0.055 for global popularity.

## 5.6 Trends: spike detection and stream sketches

| Method | Precision | Recall | Delay (days) | False alarms per month |
|---|---|---|---|---|
| Fixed threshold (baseline) | 0.056 | 1.000 | 2.0 | 15.2 |
| **z-score, production** | 0.167 | 1.000 | 2.0 | 4.5 |
| EWMA control chart | 0.300 | 1.000 | 2.0 | 2.5 |
| z-score on raw event counts | 0.034 | 1.000 | 0.8 | 25.3 |

Table: Detection of the five planted spikes.

![Daily topic activity with detected spikes.](../eval/results/figures/spikes.png){width=90%}

All detectors find every planted spike. Counting distinct members instead of raw events cuts false alarms from 25.3 to 4.5 per month. EWMA has the fewest false alarms; the z-score remains the alerting method because it is easiest to explain, and the dashboard shows both.

| Sketch | Keys | Mean absolute error | Within ε·N | Memory | Exact memory |
|---|---|---|---|---|---|
| Count-Min 5×28 (ε = 0.097) | 4,394 | 551.6 | 100% | 1.1 KB | 614 KB |
| Count-Min 5×272 (ε = 0.01) | 4,394 | 42.0 | 100% | 10.9 KB | 614 KB |
| Count-Min 5×4352 (ε = 0.0006) | 4,394 | 0.21 | 100% | 174 KB | 614 KB |
| HyperLogLog p = 10 (distinct members per topic) | 38 | 2.1% relative | – | 38.9 KB | 142 KB |

Table: Stream sketches against exact counts.

Every Count-Min estimate stays within its theoretical error bound ε·N, and the error falls as the sketch grows, as the theory predicts.

## 5.7 Spam detection

| Method | Split | Precision | Recall | F1 | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|---|
| Rules (baseline) | test | 0.500 | 1.000 | 0.667 | 0.973 | 0.625 |
| **Isolation Forest** | test | **1.000** | 0.750 | **0.857** | **0.991** | **0.917** |
| Rules (baseline) | all members | 0.571 | 1.000 | 0.727 | 0.980 | 0.679 |
| **Isolation Forest, production (≥ 0.5)** | all members | 0.571 | 1.000 | 0.727 | **0.995** | **0.958** |
| Isolation Forest without social features | all members | 0.278 | 0.625 | 0.385 | 0.931 | 0.727 |

Table: Spam detection on the eight planted spam accounts.

![Precision-recall curves for spam detection.](../eval/results/figures/spam_pr.png){width=80%}

The Isolation Forest ranks the planted accounts 1 to 7 and 12 out of 121, and its PR-AUC (0.958) is well above that of the rules (0.679): it orders accounts better, which is what a moderation queue needs. Removing the social features costs the most, because the vote ring is visible only through reciprocal upvoting. Every flag shows its reasons, for example "90% of upvotes go to members who upvote back (typical 0%)".

## 5.8 Research assistant

The test set has 30 questions: 24 answerable from the library and 6 that are not.

| Configuration | Abstention correct | Cites expected paper | Citation precision | Faithfulness (1–3) | Median latency |
|---|---|---|---|---|---|
| Gemini without retrieval (baseline) | 0.900 | – | – | – | 2.6 s |
| **Gemini Flash-Lite with retrieval** | **1.000** | **1.000** | **1.000** | **3.00** | 3.4 s |
| Ollama llama3.2:3b with retrieval (offline) | 1.000 | 0.667 | 0.833 | 2.55 | 31.7 s |
| Extractive (no model) | 1.000 | 1.000 | – | – | 0.1 s |

Table: Research assistant on the test questions.

Retrieval finds the expected paper among the six passages for every test question (Recall@6 = 1.000). The abstention threshold gives perfect balanced accuracy on the test set, whereas Gemini without retrieval answers library-less questions from its own knowledge. Twenty sampled answers were graded for faithfulness: Gemini's answers were fully supported by their cited passages, while the small local model averaged 2.55 and once attributed a figure to the wrong group of lenders. The grades were produced with AI assistance and are published in the repository for checking.

## 5.9 Ingestion: incremental and idempotent

| Stage | Bronze objects | Records | New | Unchanged | Time |
|---|---|---|---|---|---|
| Base load (90% of the snapshot) | 71 | 3,012 | 2,752 | 260 | 82.7 s |
| **Incremental night (new 10%)** | 9 | 361 | 357 | 4 | **11.2 s** |
| Replay of the same night | 80 | 0 | 0 | 0 | 3.1 s |
| Forced full reprocess | 80 | 3,373 | 0 | 3,373 | 7.8 s |

Table: Ingestion runs on a scratch database.

An incremental night processes only the nine new objects. A replay skips everything through the manifest, and a forced reprocess finds every record unchanged through its content hash and writes nothing. The corpus hash after the incremental run equals the hash of a one-shot load, so incremental loading produces the same corpus.

# 6. Limitations

- **Synthetic members.** All member activity is generated, and its patterns (Zipf popularity within topics, school-centred interests) are assumptions. A method that matches those assumptions will score well; topic popularity in recommendations is the clearest case.
- **Small member graph.** 121 members and about 4,000 edges are enough to demonstrate PageRank and Louvain, but too few to say much about real community structure.
- **Sparse association rules.** With about 1,500 saves over 2,700 papers, few itemsets reach the minimum support, so the rules scorer has low catalogue coverage.
- **Evaluation labels.** Search relevance comes from OpenAlex topic labels, which favour semantic matching. The research-assistant questions paraphrase abstracts, so retrieval recall is optimistic. The author-resolution rule was adjusted after inspecting misses on the planted set.
- **Free-tier language model.** The Gemini free tier occasionally refuses requests under load, and its terms allow prompts to be used for product improvement. This is acceptable only because Delve sends nothing but public abstracts.
- **Incremental OpenAlex updates.** The free tier cannot filter by update date, so changes to old papers arrive only with a full re-seed.
- **Not built.** Live federated search at query time, cross-encoder reranking and post editing were cut to protect the schedule.

# 7. Deployment Plan for Chanakya University

**Sign-in.** Email and password would be replaced by the university's single sign-on (SAML or OpenID Connect), with role and school taken from directory attributes and admin rights from a directory group.

**Replacing synthetic data.** Every synthetic row carries `is_synthetic = true`. Going live takes two steps and no schema change: delete the synthetic rows (real papers are kept), then run the job chain so recommendations, PageRank, trends and the warehouse rebuild from real activity. Evaluation would then continue on moderator labels and real search logs.

**Hosting.** The Compose stack fits one campus virtual machine (4 vCPUs, 16 GB RAM) for a few thousand members: PostgreSQL with pgvector, MinIO or the university's S3-compatible storage, the API behind the campus reverse proxy with TLS, and a single worker so the nightly chain never runs twice.

**Backups.** Nightly PostgreSQL dumps with write-ahead-log archiving, kept for 30 days; the bronze bucket versioned and replicated off the machine, since everything else can be rebuilt from it; and a restore drill once a term.

**Privacy.** Notes, collections, posts and member data are never sent to a hosted model. Production would use a paid Gemini tier whose terms exclude training on prompts, or run only the local model on a campus GPU server. Event logs older than 12 months would be aggregated into the warehouse and deleted.

**Scaling.** Past about 100,000 papers, BM25 would move to PostgreSQL full-text search or a search server, while the HNSW vector index scales to millions of vectors. The Count-Min Sketch and HyperLogLog let trend counting run on a stream in fixed memory. The API is stateless apart from its indexes, so it can run as several replicas.

**Moderation workflow.** Flags enter a queue nightly; a moderator reviews each one with its reasons; confirming hides the member's content and dismissing keeps it; members can appeal to a second moderator; and every decision becomes labelled data for re-tuning the threshold each term.

# 8. Conclusion

Delve meets the problem statement in full. Members can connect, discuss research, build a shared library and search any topic in one place, and the four-panel search returns external papers, library items, people and discussions together. Behind it, a bronze-silver-gold data platform keeps raw data unchanged, refreshes incrementally and idempotently, and feeds both the application and an analytics warehouse with drill-down from university to member.

Each intelligent feature applies a course method where it measurably helps, and each was evaluated against a baseline on held-out data:

- weighted hybrid search raised nDCG@10 from 0.445 to 0.637;
- MinHash with LSH and verification reached F1 0.870 on planted duplicates, against 0.222 for exact titles;
- the author rule kept all 15 homonym traps apart, where exact matching kept none;
- the blended recommender tripled the hit rate of global popularity and served new members well from their first visit;
- spike detection found every planted spike, and counting distinct members cut false alarms by more than 80%;
- the Isolation Forest ranked seven of the eight spam accounts at the top of the moderation queue;
- the research assistant never answered an unanswerable question and, with Gemini, cited only supporting passages.

The main lessons were practical. Simple, explainable methods were often enough; tuning had to follow the dev-test discipline even when the test split disagreed; and the evaluation was most convincing when it read the same constants the running application uses. The main limitation is that member activity is synthetic, so the next step is a pilot with real members, whose activity can replace the synthetic data without any change to the schema.

# References

1. Broder, A. Z. (1997). On the resemblance and containment of documents. *Proceedings of Compression and Complexity of Sequences*, 21–29.
2. Leskovec, J., Rajaraman, A., & Ullman, J. D. (2020). *Mining of Massive Datasets* (3rd ed.). Cambridge University Press.
3. Page, L., Brin, S., Motwani, R., & Winograd, T. (1999). *The PageRank citation ranking: Bringing order to the web*. Stanford InfoLab Technical Report.
4. Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *Proceedings of ACM SIGIR*, 758–759.
5. Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
6. Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. *Proceedings of EMNLP-IJCNLP*, 3982–3992.
7. Han, J., Pei, J., & Yin, Y. (2000). Mining frequent patterns without candidate generation. *Proceedings of ACM SIGMOD*, 1–12.
8. Blondel, V. D., Guillaume, J.-L., Lambiotte, R., & Lefebvre, E. (2008). Fast unfolding of communities in large networks. *Journal of Statistical Mechanics*, P10008.
9. Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation forest. *Proceedings of IEEE ICDM*, 413–422.
10. Cormode, G., & Muthukrishnan, S. (2005). An improved data stream summary: The count-min sketch and its applications. *Journal of Algorithms*, 55(1), 58–75.
11. Flajolet, P., Fusy, É., Gandouet, O., & Meunier, F. (2007). HyperLogLog: The analysis of a near-optimal cardinality estimation algorithm. *Proceedings of AofA*, 137–156.
12. Ward, J. H. (1963). Hierarchical grouping to optimize an objective function. *Journal of the American Statistical Association*, 58(301), 236–244.
13. Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems*, 33, 9459–9474.
14. Priem, J., Piwowar, H., & Orr, R. (2022). OpenAlex: A fully-open index of scholarly works, authors, venues, institutions, and concepts. *arXiv:2205.01833*.

# Appendix A. Libraries and Models

The brief asks the report to explain what each library and pretrained model does in the design and why it was chosen.

| Library or model | What it does in Delve | Why it was chosen |
|---|---|---|
| FastAPI, Uvicorn | HTTP and streaming API; ASGI server | Typed and fast; its OpenAPI schema generates the front-end types |
| Pydantic, pydantic-settings | Request and response validation; settings from environment variables | Validation at the trust boundary; configuration never lives in code |
| SQLAlchemy 2, Alembic, psycopg 3 | ORM, migrations and PostgreSQL driver | Mature, typed and reproducible schema from an empty database |
| pgvector | Vector columns and HNSW indexes in PostgreSQL | One database for relational data and vector search |
| argon2-cffi, PyJWT | Password hashing; signed session tokens | Current recommended password hash; small standard token library |
| APScheduler | Nightly job chain in the worker | Scheduling without extra infrastructure such as a message broker |
| httpx, tenacity | HTTP client for connectors; retries with back-off and jitter | Timeouts and a mock transport for tests; declarative retry policy |
| minio, pyarrow | Object storage client; typed Parquet files | Light S3 client; columnar files that DuckDB reads directly |
| feedparser | Parsing arXiv Atom and RSS feeds | Handles the many feed format variants |
| sentence-transformers, `all-MiniLM-L6-v2`, PyTorch (CPU) | 384-dimension embeddings for papers, chunks, posts, topics and interests | Small (about 90 MB) and fast on a laptop CPU with good semantic quality |
| bm25s, PyStemmer | In-memory BM25 indexes with stemming | Indexes the corpus in under a second; no search server needed |
| datasketch | MinHash, LSH and HyperLogLog | Standard implementations that choose LSH bands and rows for a target similarity |
| rapidfuzz | Jaro-Winkler similarity for author names | Fast string metrics with a small API |
| NetworkX | PageRank, Louvain communities, graph layout | Graphs are small, so a pure-Python library is fast enough and easy to explain |
| scikit-learn | Isolation Forest, logistic regression, evaluation metrics, silhouette, adjusted Rand index | The reference implementation of each method |
| SciPy, NumPy | Ward linkage, sparse matrices, rank percentiles; array computation for trends and the Count-Min Sketch | The standard numerical stack |
| mlxtend, pandas | FP-Growth itemsets and association rules | The standard Python FP-Growth implementation, as taught in the course |
| DuckDB | Gold-layer star schema over Parquet | In-process columnar SQL; no extra server |
| google-genai, Gemini Flash-Lite | Hosted answer generation for Ask Delve | Free tier with fast first tokens; used only for public abstracts |
| Ollama, `llama3.2:3b` | Local answer generation when Gemini is unavailable | Runs on a laptop CPU in about 3 GB of RAM; keeps the assistant offline-capable |
| Matplotlib | Evaluation and report figures | Standard static plotting |
| React 19, Vite, TypeScript | User interface, build tooling, static typing | App-like single-page experience; fast builds; catches mismatches early |
| React Router, TanStack Query, openapi-fetch | Routing, server-state caching, typed API client | Keeps server state out of components and types in sync with the API |
| Tailwind CSS, Motion, lucide-react | Styling on design tokens, animation, icons | Restyling never touches components; animations respect reduced motion |
| vite-plugin-pwa, Recharts, react-markdown | Installable offline shell; dashboard charts; safe Markdown rendering | Little configuration; declarative charts; raw HTML in posts is escaped |
| pytest, Ruff, ESLint, Prettier | Tests, linting and formatting | Standard, fast tooling enforced by `make test` |
| PostgreSQL 17, MinIO, nginx, Ollama (Docker images) | Database, object storage, web server, local model server | Open source and run with one Docker Compose command |

Table: Libraries, models and services.

# Appendix B. Reproducing the Results

1. Copy `.env.example` to `.env` and set a `SEED_PASSWORD`. A Gemini key is optional.
2. Run `make up` to start the stack.
3. Run `make reset-demo` to build a clean database from the snapshot, generate the synthetic university and run all jobs (about five minutes).
4. Run `make eval` to regenerate every result. The summary is written to `eval/results/summary.md`, with the figures in `eval/results/figures/`.
5. Open `http://localhost:8080` and sign in with a demo account listed in the README.

Latencies depend on the machine, and the hosted-model answers can vary between calls; every other number is identical on each run.
