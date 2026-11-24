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

### Phase 5
- **Search.** Four panels (Papers, Chanakya library, People, Posts). Each runs BM25 (`bm25s`, Snowball stemming) and dense retrieval (MiniLM vectors, pgvector cosine) and fuses the two ranked lists with reciprocal rank fusion (k = 60). A DOI or arXiv ID short-circuits to an exact lookup. Every result carries an `explain` object (BM25 rank, dense rank, RRF, PageRank, prior, final) shown as "Why this result?" in demo mode (`/?demo=1`). BM25 indexes live in the API process and rebuild when the panel's rows change, so a new post is searchable within 15 s. p95 latency for all four panels: ~50 ms locally.
- **Search evaluation.** 50 queries (20 dev / 30 test). Relevance = OpenAlex `primary_topic` labels (a classifier, not our index); 8 vague topic names were rewritten by hand, sets unchanged (`eval/datasets/README.md`). On test, dense alone (nDCG@10 0.655) beats BM25 (0.449) and plain RRF (0.558). Weighting the dense list in RRF, tuned on dev (w = 8), recovers most of it (0.641) and keeps BM25's extra recall (Recall@50 0.881 vs 0.858 dense only). The PageRank boost did not help on dev by the 0.005 noise floor, so its weight is 0 for Papers. On Library the dev-tuned PageRank/save prior (λ = μ = 0.01) lowers test nDCG (0.701 → 0.680): with 20 dev queries the gain did not transfer. Caveat: topic labels reward semantic matching, so this set favours dense retrieval; name and acronym queries (where BM25 shines) are under-represented.
- **Near-duplicates.** Word 3-gram shingles of title + first 300 abstract characters, MinHash (128 perm.), LSH for Jaccard 0.7 (14 bands × 9 rows), then verification: title Jaccard ≥ 0.7 or one title wholly inside the other, no conflicting numbers ("Cancer statistics, 2019" vs "2018"), years within 1, a shared author surname. The sweep runs in ingestion `finalize` and nightly; the keeper is the real (non-synthetic), oldest record; saves and attachments move to it. All 68 planted near-duplicates found (80/80 with the exact-ID step) at precision 0.76 vs exact-title recall 0.44; most "false" pairs are genuine duplicate records inside OpenAlex.
- **Author resolution.** Mentions from every source's silver authorships (14k), blocked on surname + first initial. Hard IDs decide when present (same ID = same person, two IDs from one source = two people). Otherwise a threshold rule: compatible given names, Jaro-Winkler ≥ 0.85 for full names, plus context (a shared co-author, or paper-embedding cosine ≥ 0.6, ≥ 0.8 for initials-only names). Union-find never joins clusters with conflicting IDs. Pairwise F1 0.992 vs 0.624 for exact name; all 15 homonym traps kept apart (exact name: 0). Logistic regression trained on half the planted people matches the rule on the other half. The rule was adjusted after inspecting misses on the full planted set, so its number is optimistic; the regression is the clean check. Affiliation is not in silver, so that feature is left out.
- **PageRank.** Citation graph 2,690 nodes / 5,732 edges; member graph 121 nodes / 4,014 weighted edges (follow 1.0, reply 0.6 capped at 3, upvote 0.2 capped at 1.0, co-save 0.3 to the 5 most similar savers), 9 Louvain communities. Members with an open spam flag have their outgoing edges weighted 0.2×; confirmed spam is excluded. Scores are stored as rank percentiles.
- **Cut:** live federated OpenAlex/arXiv search (MAIN_PROMPT §13 cut list #2), to keep the schedule.
