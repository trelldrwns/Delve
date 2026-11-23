# Delve: the Chanakya University research commons

Data Mining and Warehousing, V Semester B.Tech, summative mini-project. Submission 28-11-2026.

> Skeleton. Each phase appends notes and decisions here; final prose is written in phase 11.

## 1. Introduction and goals

## 2. Architecture

- 2.1 Services (Docker Compose: db, minio, api, worker, web, ollama)
- 2.2 Request flow and the front end (SPA, floating dock, search surface)
- 2.3 Architecture diagram

## 3. Data design

- 3.1 App database (Postgres + pgvector), ER diagram
- 3.2 Medallion lakehouse: bronze (raw, immutable), silver (Parquet), gold (DuckDB star schema)
- 3.3 Gold star schema and dashboard views

## 4. Data acquisition (F4)

- 4.1 Sources and polite extraction (OpenAlex, arXiv, Semantic Scholar, RSS)
- 4.2 ELT: bronze → silver → Postgres; incremental loads, idempotency
- 4.3 Seed corpus snapshot and reproducibility
- 4.4 Synthetic university and planted ground truth

## 5. Methods (what each feature does, and why this method)

- 5.1 Unified search: BM25 + dense + RRF + PageRank (F5)
- 5.2 De-duplication: exact IDs, MinHash + LSH (F5)
- 5.3 Author entity resolution (F5)
- 5.4 PageRank on the citation and member graphs
- 5.5 Recommendations: content, item-item, FP-Growth, blend, cold start (F6)
- 5.6 Trends, spikes, stream sketches, spam detection (F7)
- 5.7 Research assistant: RAG with provider fallback (F8)
- 5.8 Warehouse and institutional analytics (F9)

## 6. Evaluation

- 6.1 Protocol, splits, seeds, reproducibility (`make eval`)
- 6.2 Results tables and figures per component

## 7. Limitations

## 8. Deployment plan for Chanakya

- SSO, replacing synthetic data via `is_synthetic`, hosting, backups, privacy and the hosted-LLM policy, scaling, moderation workflow

## 9. Libraries and models

See [libraries.md](libraries.md).

## Appendix: build notes by phase

### Phase 0
- MinIO stopped publishing images to Docker Hub and Quay in 2025; the stack uses Chainguard's from-source MinIO build (`cgr.dev/chainguard/minio`), pinned by digest. It ships `mc`, so one image serves the server, its healthcheck and bucket creation.
- The search bar is the dock itself: the input is always in the DOM (zero width, transparent) so that `focus()` inside the tap handler opens the iOS keyboard. Keyboard avoidance reads `window.visualViewport` and writes CSS variables directly to the DOM so the bar rides above the keyboard without React re-renders.

### Phase 1
- Schema: 33 tables from MAIN_PROMPT §5.1 in one Alembic migration (round-trip tested, `alembic check` clean). HNSW cosine indexes on all six embedding columns. Member-generated tables carry `is_synthetic`, so synthetic data can be replaced without a schema change.
- Auth: argon2id hashes, short-lived access JWT plus a refresh JWT scoped to `/api/auth`, both httpOnly cookies. Roles are checked server-side; `/api/admin/*` returns 403 for non-admins. Login and sign-up are rate-limited.
