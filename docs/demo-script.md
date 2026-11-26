# Demo script and viva preparation

A timed walkthrough of 9 minutes, then likely viva questions with short answers. Every number quoted here comes from `eval/results/summary.md`; section 6 of the report has the full tables.

## Before the demo (10 minutes earlier)

1. Run `make up`. If the database is not in its demo state, run `make reset-demo` (about 5 minutes).
2. Start the local model, so the fallback can be shown: `docker compose --profile local-llm up -d ollama`.
3. Ask one question in Ask Delve once beforehand. This loads the local model, and the answer is then cached.
4. Open two browser windows:
   - **A:** a phone-sized window (DevTools device mode, about 390 × 844), signed in as `student@delve.example.org`
   - **B:** a desktop window, signed in as `admin@delve.example.org`
5. In window A, open `http://localhost:8080/?demo=1` once, so search shows "Why this result?".
6. Keep `eval/results/summary.md` and `docs/report/report.md` open in an editor tab.

Every demo account uses `SEED_PASSWORD`.

## Walkthrough (9 minutes)

| Time | Where | Do | Say |
|---|---|---|---|
| 0:00–0:45 | Slide or README | Show the architecture diagram | "Delve is the research commons. Phone-first PWA, FastAPI, Postgres with pgvector, a MinIO lakehouse and a DuckDB warehouse. Everything runs offline from a committed snapshot of 2,690 real papers. The 121 members are synthetic, in the same tables as real data, flagged `is_synthetic`." |
| 0:45–1:45 | A: Home | Scroll the For you feed. Tap the dock's Search button | "For you mixes people and topics I follow with recommended posts. The search button morphs the dock into the search bar, and on a phone the keyboard opens on the same tap." |
| 1:45–3:00 | A: Search | Type `graph neural networks`. Show the four panels. Open "Why this result?" on the first paper | "One query, four panels: external papers, our library, people, posts. Each panel fuses BM25 and dense vectors with reciprocal rank fusion. Here is the breakdown: BM25 rank, dense rank, fused score. Weighted RRF scores nDCG@10 0.64 against 0.45 for BM25 alone." |
| 3:00–3:45 | A: Paper page | Open a paper. Point at its sources, "also saved" and the discussions | "This paper came from several sources and appears once: exact IDs first, then MinHash with LSH for near-duplicates. On the planted duplicates that gives F1 0.87, against 0.22 for exact title matching." |
| 3:45–5:00 | A: Ask | Switch Search to Ask. Ask "How do graph neural networks use message passing between nodes?" (a test question from `eval/datasets/rag_qa.jsonl`) | "Ask Delve retrieves six passages, then answers with citations. Each chip opens its passage. Gemini answers first; if it fails, the local model takes over, then an extractive mode, so it works with no internet. A question the library cannot answer gets an honest refusal." Then ask "What is the traditional recipe for Mysore pak?" to show the abstention. |
| 5:00–5:45 | A: Library | Open the Library: the For you rail, a collection, a private note | "Recommendations blend content, item-item, association rules, social and popularity, and each shows its reason. Notes are private: never shown to others, never searched, never sent to an LLM." |
| 5:45–6:30 | A: sign out, sign in as `newstudent@delve.example.org` | Go through onboarding: pick a school and three topics, follow the suggested people | "A brand-new student has no history. Onboarding seeds the profile, and recommendations start from topic popularity and slide to personal signals over the first three saves." |
| 6:30–8:15 | B: Admin dashboard | Overview → click a school in the drill-down → a topic → a member. Then Collaboration (matrix, community map), Trends & alerts (a planted spike), Moderation (a spam flag with its reasons) | "The dashboard runs on the DuckDB star schema: four facts, five dimensions. Drill-down goes university, school, topic, member. The collaboration matrix comes from `fact_interaction`. This alert is a planted spike, found by the z-score and EWMA detectors. This flag is from the Isolation Forest; a person confirms or dismisses it." |
| 8:15–9:00 | B: Admin → Evaluation, or `summary.md` | Show the results table | "Every feature is measured against a baseline on held-out data, and `make eval` regenerates every number from a clean reset. The limitations are in the report: synthetic members, a small graph, labels that favour dense search." |

**If something fails during the demo:**

- Gemini times out: let the fallback happen and point at the status line ("Gemini isn't answering, asking the local model…"). That is the feature.
- The admin dashboard shows a 503: run `make jobs JOBS=warehouse` (about 7 seconds).
- Everything is broken: `make reset-demo`, and continue with the report while it runs.

---

## Viva questions and answers

### Data and warehousing

**Why a medallion lakehouse and not just Postgres?**
Bronze keeps every raw response, byte for byte. A parser bug is fixed by re-parsing bronze, with no new API calls, and the committed snapshot is bronze. Silver is the typed, cleaned layer that both the app database and the warehouse read. Gold is a star schema shaped for analytics, so dashboard queries never load the app database.

**What is the grain of each fact table?**
`fact_event`: one row per event. `fact_save`: one row per save. `fact_post`: one row per post, with comment and upvote counts as measures. `fact_interaction`: one row per member-to-member interaction (reply, upvote, follow, co-save), with both members' schools.

**Why give each fact row only one topic?**
A paper can have up to 3 topics. Several topics per fact row would double-count events in every topic total. We store the primary topic, and the trends job keeps the multi-topic counts. A bridge table would be the alternative if multi-topic analytics were needed.

**How is ingestion incremental and idempotent?**
Each source has a watermark. For example, OpenAlex filters by publication date, and RSS uses ETag and Last-Modified headers. The manifest records every processed bronze object, so a re-run skips them. Each source record has a content hash, so even a forced reprocess writes no new rows. The ingestion runner shows that a full reprocess ends with the same counts and corpus hash as the incremental run.

**Why DuckDB for the warehouse?**
It runs in-process, so there is no extra server, and it reads Parquet directly from MinIO through `httpfs`. Aggregations over this data take milliseconds. The API opens the file read-only. The build job writes a side file and swaps it in atomically.

**How do you keep synthetic data separate from real data?**
Same tables, with an `is_synthetic` flag. `python -m delve.synth --clear` deletes only synthetic rows, so going live needs no schema change. The corpus hash ignores synthetic sources.

### Search and de-duplication

**Why BM25 plus dense retrieval?**
BM25 is strong on names, acronyms and rare words. Dense vectors are strong on meaning and paraphrase. Reciprocal rank fusion combines the two ranked lists without calibrating their scores.

**Why did dense retrieval alone beat RRF?**
The relevance labels come from OpenAlex topic labels, which reward topical similarity. That is the dense model's strength. Plain RRF gave BM25 equal weight, so we tuned a dense weight on the dev queries (w = 8). BM25 still adds recall at depth (Recall@50). We report the bias as a limitation.

**What does PageRank add?**
On dev it did not improve Papers nDCG@10 by our 0.005 noise floor, so its weight there is 0. In the Library, PageRank (λ = 0.001) plus a save prior (μ = 0.01) gained 0.0105 on dev, so they are on, although test dropped from 0.710 to 0.693. It is still shown in "Why this result?" and on paper pages. We followed the rule "tune on dev, report test", even where test disagreed.

**How does MinHash + LSH work, and why 14 × 9?**
MinHash estimates the Jaccard similarity of two shingle sets from 128 hash minimums. LSH splits the signature into bands. Two papers become candidates if any band matches exactly. With b = 14 bands of r = 9 rows, the candidate probability `1 − (1 − s^r)^b` rises steeply around s = 0.7, our target threshold. Candidates are then verified with title, year, number and author rules.

**What were the dedup false positives?**
Most were genuine duplicate records inside OpenAlex itself (the same paper indexed twice), not errors. The number rule stops annual reports ("Cancer statistics, 2018" vs "2019") from merging.

### Author resolution and graphs

**How do you avoid merging two different people with the same name?**
Name similarity is necessary but not sufficient. We also need context: a shared co-author, or similar paper embeddings. Hard IDs (ORCID, OpenAlex) always win, and union-find never joins clusters with conflicting IDs. All 15 planted homonym traps stay apart; exact-name matching merges all 15.

**Isn't the rule over-fitted?**
Partly: we adjusted it after inspecting misses on the planted set, and the report says so. That is why we also trained a logistic regression on half of the planted people and tested it on the other half. It matches the rule.

**Explain PageRank in one sentence.**
A node is important if important nodes point to it. It is the stationary distribution of a random surfer who follows edges, and with probability 0.15 jumps to a random node.

**How do you stop a vote ring from raising its own PageRank?**
Members with an open spam flag have their outgoing edges weighted 0.2×, and confirmed spammers are removed from the graph. The spam job runs before PageRank for that reason.

### Recommendations

**Why is topic popularity so close to the blend?**
The synthetic saves are drawn Zipf-like within each member's topics, which is exactly what the topic-popularity scorer models. The blend still wins: Hit@10 0.52 against 0.46, nDCG@10 0.166 against 0.150, with wider catalogue coverage. We report this as a limitation of synthetic data.

**How does cold start work?**
With 0 saves the weights are fixed: content from onboarding topics (0.4) and topic popularity (0.6). Over the first 3 saves they slide linearly to the weights tuned on validation.

**Why FP-Growth instead of Apriori?**
Same frequent itemsets, but FP-Growth needs two passes over the data and no candidate generation. Our baskets (members and their collections) are sparse, so support is low and the rules cover few papers. The coverage column in the results shows this.

**How did you split the data?**
By time: the last 4 weeks of saves are the test set, the 4 weeks before them are validation, and everything older is training. Leave-one-out is run as a check.

### Trends, sketches and spam

**Why count distinct members and not events?**
One session creates several same-topic events, so raw counts are clumpy and noisy. Distinct members cut z-score false alarms from 25 to about 4.5 per month at the same recall. A single account also cannot fake a spike.

**How do you handle the weekly cycle?**
We divide each day's count by a university-wide weekday index: the mean of that weekday over 8 weeks, over the mean of all 56 days. A single topic has too few events per weekday to estimate its own index.

**z-score vs EWMA?**
The z-score compares one day with the 28-day baseline, so it reacts fast to sharp spikes. EWMA smooths, `e = λx + (1 − λ)e_prev` with λ = 0.3, so it has fewer false alarms and catches gradual ramps, but it alerts a little later.

**What does the Count-Min Sketch guarantee?**
With width w = ⌈e/ε⌉ and depth d = ⌈ln(1/δ)⌉, each estimate is at most the true count plus εN, with probability 1 − δ. It never underestimates. We measured the error against exact counts at several widths, and every key stayed within εN.

**Why Isolation Forest for spam?**
We have very few labelled spammers, so a supervised classifier would over-fit. Isolation Forest isolates unusual points with random splits: anomalies need fewer splits. It flags at 0.5, the boundary from the original paper, not a value tuned on our labels. The rules are the baseline.

**What happens after a flag?**
It goes to the Moderation queue with its reasons. A person confirms (the member's content is hidden) or dismisses it. The model never acts alone.

### Research assistant

**How do you stop the model from making things up?**
Four ways:

1. It answers only from the six retrieved passages.
2. It must cite each claim as `[n]`, and the validator removes any citation that does not match a passage.
3. It abstains when the best passage is not similar enough (cosine < 0.41, tuned on the dev questions).
4. The prompt tells it to say when the passages do not answer.

Faithfulness was graded on a sample, and the hallucinations found came from the small local model.

**Why abstain on cosine and not on the fused score?**
RRF depends only on ranks, so the top fused score is about the same whether or not anything relevant exists. Cosine similarity measures how close the best passage actually is.

**What if there is no internet?**
Gemini fails, so Ollama answers locally. Without Ollama, the extractive mode picks the sentence closest to the question from each of the top 3 passages, with valid citations. The app never dead-ends.

**What do you send to Google?**
Only the question and abstracts of public papers. Notes, collections, posts and member data are never sent. In production we would use a paid tier that does not train on prompts, or a campus GPU server running Ollama.

### Evaluation and engineering

**How do you know your numbers are reproducible?**
Fixed seeds everywhere (42), a committed corpus snapshot verified by checksums, and ground truth written with stable IDs. `make reset-demo && make eval` regenerates every number, and each result file records the git SHA, corpus hash, seed and timestamp. Only latencies and LLM generations can vary.

**What would you do with another month?**
Live federated search, a cross-encoder reranker for Ask Delve, real labelled search logs instead of topic labels, SSO, and a hand-labelled sample of real spam to re-tune the threshold.

**What was the hardest bug?**
Two candidates. First, the API key leak: `httpx` logged full request URLs, including OpenAlex's `api_key` parameter. We rotated the key, silenced the logger and added a regression test. Second, iOS opens the keyboard only if `focus()` runs synchronously inside the tap handler. So the search input is always mounted in the dock, at zero width.
