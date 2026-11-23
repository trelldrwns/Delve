# Delve: Progress

**Deadline:** 28-11-2026 · **Current phase:** 1 (built; awaiting user check) · **Last updated:** 23-11-2026

> Claude Code: update this file at the end of every task. Tick the boxes, fill in the evaluation results table, and add to the Decisions log whenever you make a non-trivial choice. Keep entries short.

---

## Phase checklist

### Phase 0: Foundations (target Mon 23)
- [x] Repo scaffold, `.gitignore`, `.env.example`, pre-commit with secret check
- [x] docker-compose (db, minio + init, api, worker, web, ollama profile) with healthchecks; Makefile
- [x] FastAPI skeleton, settings, `/api/health`, Alembic configured
- [x] Vite + React + TS + Tailwind v4; tokens (light/dark); fonts self-hosted; theme provider
- [x] AppShell + router; **floating dock + search morph prototype** (verified on a real iOS and Android phone)
  - verified by the user on a real phone (23-11); close-morph glitch fixed in 850c467
- [x] PWA manifest stub
- [x] `docs/report/` skeleton + `libraries.md`

### Phase 1: Data model and auth (target Mon 23)
- [x] All tables, indexes and HNSW via Alembic
- [x] Schools and topics seeded from config
- [x] Auth: register, login, refresh, logout, me; argon2; cookies; rate limit; role guard
- [x] Sign in / Sign up screens
- [x] Auth tests

### Phase 2: Ingestion and seed corpus, F4 (target Tue 24)
- [ ] Shared connector base (rate limit, retry, bronze write, key stripping)
- [ ] OpenAlex, arXiv, Semantic Scholar, RSS connectors
- [ ] bronze → silver Parquet → Postgres load; exact-ID canonicalisation
- [ ] Embeddings service; RAG chunks
- [ ] Watermarks, content hashes, manifest, run log; APScheduler worker
- [ ] Live pull with citation-neighbourhood expansion (1,500–3,000 papers); edge count logged
- [ ] Snapshot committed; `make seed SOURCE=snapshot` works offline
- [ ] Idempotency + incremental tests

### Phase 3: Synthetic university and ground truth (target Tue 24)
- [ ] Members (~120, 6 schools, roles), interests, member–author links
- [ ] Follows (members and topics)
- [ ] Posts, comments, votes, saves, collections, events over 6 months with weekly seasonality
- [ ] Planted: duplicates, author variants (+ homonym traps), spam accounts, topic spikes
- [ ] `ground_truth/*.csv` + README; sanity figures

### Phase 4: Core social app, F1–F3 (target Tue 24 to Wed 25)
- [ ] Onboarding (4 steps)
- [ ] Profiles, follows (members and topics)
- [ ] Compose sheet; post detail with thread replies; upvotes; resolve answer
- [ ] Home (For you / Following); Commons (Hot/New/Top/Unanswered + filters); topic pages
- [ ] Library: save, collections, private notes, add by URL/DOI/arXiv, Chanakya library with counts
- [ ] Paper detail page
- [ ] Notifications
- [ ] Event logging everywhere; loading, empty and error states on every screen

### Phase 5: Unified search, dedup, author linking, PageRank, F5 (target Wed 25)
- [ ] BM25 (`bm25s`) indexes: papers, posts, people
- [ ] Dense retrieval (pgvector) + RRF + `explain`
- [ ] Live federated search (flagged, with timeout)
- [ ] MinHash + LSH near-duplicate merge
- [ ] Author entity resolution (rule + logistic regression)
- [ ] PageRank: citation graph + member graph; Louvain communities
- [ ] Search surface wired: four panels, chips, see-all, "Why this result?"
- [ ] `queries.jsonl` (50, dev/test split) + search, dedup and author evaluation runners

### Phase 6: Recommendations, F6 (target Thu 26)
- [ ] Profile vectors; content-based; item-item; FP-Growth; blend with reasons
- [ ] People recommendations; post recommendations for the feed
- [ ] Cold start path
- [ ] Nightly job → `recs_cache`, `paper_also_saved`; UI wired
- [ ] Recommendations evaluation runner incl. cold-start breakdown

### Phase 7: Trends, spikes and spam, F7 (target Thu 26)
- [ ] Daily topic counts; trending score
- [ ] Spike detection (z-score + EWMA); alerts + notifications
- [ ] Count-Min Sketch + HLL with error report
- [ ] Spam features; Isolation Forest; rules baseline; flag queue
- [ ] Spikes and spam evaluation runners

### Phase 8: Research assistant (RAG), F8 (target Thu 26 to Fri 27)
- [ ] Retrieval reuse; abstention threshold
- [ ] Provider chain: Gemini → Ollama → extractive; SSE streaming
- [ ] Citation validator; cache; logs
- [ ] Ask mode UI: answer view, citation chips, passage panel
- [ ] (optional) cross-encoder rerank
- [ ] `rag_qa.jsonl` + RAG evaluation runner (Gemini, Ollama, no-retrieval)

### Phase 9: Warehouse and admin dashboard, F9 (target Fri 27)
- [ ] Silver export of activity; DuckDB gold star schema job
- [ ] Topic hierarchical clustering + silhouette
- [ ] Admin pages: Overview, Topics, Collaboration, Library, Trends & alerts, Moderation, Pipeline, Evaluation
- [ ] Drill-down university → school → topic → member (URL state)

### Phase 10: Polish, performance and resilience (target Fri 27)
- [ ] Motion pass (shared elements, sheets, tabs, staggers, reduced motion)
- [ ] PWA icons, offline shell, install
- [ ] Accessibility pass
- [ ] Performance pass (code splitting, prefetch, virtualisation)
- [ ] `make reset-demo` from a clean clone

### Phase 11: Final evaluation, report, README, demo (target Sat 28)
- [ ] Clean `make eval`; results committed
- [ ] Report complete (architecture, data design, methods + why, evaluation, limitations, deployment plan, libraries)
- [ ] README (setup, architecture, demo accounts, reproduce results, troubleshooting)
- [ ] `docs/demo-script.md` + viva Q&A
- [ ] Submitted

---

## Evaluation results (fill as runners land; test split unless noted)

| Component | Metric | Baseline | Ours | Notes |
|---|---|---|---|---|
| Search: Papers | nDCG@10 | BM25: – · Dense: – | Hybrid: – · +PageRank: – | |
| Search | MRR / Recall@10 | – | – | |
| Search | Latency p95 | – | – | |
| Dedup | F1 | Exact title: – | MinHash+LSH: – | best threshold: – |
| Author linking | Pairwise F1 | Exact name: – | Rule: – · LogReg: – | homonym traps: – |
| Recommendations | Hit@10 / nDCG@10 | Random: – · Popularity: – | Blend: – | coverage: – |
| Recommendations: cold start | Hit@10 at 0/1/3/5 saves | – | – | |
| Spikes | Precision / Recall / Delay | Fixed: – | z: – · EWMA: – | CMS error: – |
| Spam | PR-AUC / F1 | Rules: – | IForest: – | |
| RAG | Recall@6 / Citation precision | No-retrieval: – | Gemini: – · Local: – | faithfulness: – |
| Ingestion | Incremental vs full time | Full: – | Incremental: – | idempotent: – |
| Topic clusters | Silhouette | – | – | |

---

## Decisions log

| Date | Decision | Why |
|---|---|---|
| 22-11 | App name **Delve**; mobile-first + web; Threads-style flow; minimal design with polished motion | User |
| 22-11 | Monotone palette + Chanakya gold | User |
| 22-11 | Floating dock (Home, Commons, Library, Compose + Search at end); profile and notifications on the header avatar and bell | User |
| 22-11 | Search button morphs the dock into a full-width search bar; keyboard opens on tap; bar rides above the keyboard; ⌘K and `/` on desktop | User |
| 22-11 | Commons forum where every post lands | Brief + user |
| 23-11 | Search = BM25 + dense vectors, fused with RRF, + PageRank signal | User + Claude |
| 23-11 | PageRank on two graphs: citation (papers) and member (people) | User |
| 23-11 | Dedup = exact IDs → MinHash + LSH; author entity resolution | User (taught in course) |
| 23-11 | RAG with Gemini Flash (low thinking) default, Ollama small model fallback, extractive last resort | User + Claude (keeps the free/local requirement) |
| 23-11 | Recommendations, author linking, spikes, spam, ingestion methods and the evaluation plan approved as in MAIN_PROMPT §8–9 | User |
| 23-11 | Stack as in MAIN_PROMPT §2; admin dashboard built natively in React on DuckDB | User |
| 23-11 | Gold `#AC8500`; `--gold-text #8A6A00` on light (contrast), `#C9A43A` on dark; never white on gold | Claude (WCAG check) |
| 23-11 | Schools: Engineering; Management Sciences; Law, Governance and Public Policy; Biosciences; Natural Sciences and Mathematics; Arts, Humanities and Social Sciences | User |
| 23-11 | OpenAlex API key required (since Feb 2026); seed corpus snapshot committed for offline reproduction | Claude (verified) |
| 23-11 | npm instead of pnpm | pnpm/corepack not installed on the dev machine; npm ships with Node, one less tool to install |
| 23-11 | MinIO image = `cgr.dev/chainguard/minio` pinned by digest; `mc` from the same image does healthcheck + bucket init | MinIO stopped publishing Docker Hub/Quay images; Chainguard builds it from source |
| 23-11 | Host ports configurable in `.env` (defaults db 5433, api 8010, minio 9010/9011, web 8080) | 5432/8000/9000/9001 already used on the dev machine |
| 23-11 | Structured logging = stdlib `logging` with a JSON formatter (no structlog) | One line per event, `extra=` fields merged; no extra dependency |
| 23-11 | Secret check = `scripts/check-secrets.sh` grep hook (no gitleaks) | gitleaks not installed; MAIN_PROMPT allows a simple grep hook |
| 23-11 | Resolved versions: React 19.3, React Router 8, Motion 14, Vite 8, TypeScript 6, Tailwind 4.3, FastAPI 0.165, SQLAlchemy 2.1 | Current releases at build time; lockfiles committed |
| 23-11 | Search bar = the dock itself; input always mounted (0 width, transparent); keyboard offset via visualViewport → CSS vars written outside React | iOS opens the keyboard only on synchronous focus() in the tap handler; no re-render during keyboard animation |
| 23-11 | Tests use a separate `delve_test` DB on the compose Postgres, migrated once per run, truncated per test | Real Postgres (pgvector, enums, NULLS NOT DISTINCT) instead of SQLite fakes |
| 23-11 | Auth: argon2id; JWT access 15 min (cookie path `/`) + refresh 14 days (path `/api/auth`); httpOnly, SameSite=Lax, Secure outside dev; admins can't self-register | MAIN_PROMPT §F1; refresh cookie never sent to other endpoints |
| 23-11 | Refresh tokens are stateless (no revocation list) | Simplest; logout clears cookies. Add a `token_version` column if revocation is needed |
| 23-11 | Rate limit = in-process sliding window (login: 20/5 min per IP and 8/5 min per email; register 10/h per IP) | Single API process; no Redis needed |
| 23-11 | Error shape `{error: {code, message}}` via global handlers | MAIN_PROMPT §10 |
| 23-11 | `saves` unique on (user, paper, collection) with NULLS NOT DISTINCT; `comments.post_id` FK added with use_alter (posts↔comments cycle) | One "unfiled" save per paper; avoids a circular create order |
| 23-11 | openapi-typescript run via pinned `npx` (7.13.0), not installed | It peer-requires TypeScript 5; the project uses 6 |
