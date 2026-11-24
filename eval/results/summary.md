# Evaluation summary

Regenerate with `make eval`.

## authors

git `903216f` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T03:47:54+00:00

| method | precision | recall | f1 | homonym traps kept apart (test) | homonym traps kept apart (all) |
|---|---|---|---|---|---|
| Exact normalised name (baseline) | 0.708 | 0.557 | 0.624 | 0/10 | 0/15 |
| Threshold rule (production) | 1.000 | 0.984 | 0.992 | 10/10 | 15/15 |
| Logistic regression | 1.000 | 0.984 | 0.992 | 10/10 | 15/15 |

## dedup

git `903216f` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T03:47:52+00:00

| method | precision | recall | f1 | recall_all_80 | pairs |
|---|---|---|---|---|---|
| Exact normalised title (baseline) | 0.136 | 0.441 | 0.208 | 0.525 | 213 |
| MinHash+LSH, no verification (J≥0.7) | 0.660 | 1.000 | 0.795 | 1.000 | 103 |
| MinHash+LSH + verify (production, J≥0.7) | 0.764 | 1.000 | 0.866 | 1.000 | 89 |
| MinHash+LSH + verify (best F1, J≥0.8) | 0.791 | 1.000 | 0.883 | 1.000 | 86 |

## graph

git `903216f` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T03:47:55+00:00

| graph | nodes | edges | density | communities | top PageRank |
|---|---|---|---|---|---|
| Citation (papers) | 2690 | 5732 | 0.001 | – | Quantum theory, the Church–Turing principle and the universal quantum computer |
| Member | 121 | 4014 | 0.276 | 9 | kavyakaur |

## recs

git `48f1105` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T07:27:18+00:00

| method | Hit@10 | nDCG@10 | coverage | ILD |
|---|---|---|---|---|
| random | 0.011 | 0.002 | 0.285 | 0.930 |
| popularity (global) | 0.078 | 0.016 | 0.006 | 0.892 |
| content | 0.056 | 0.013 | 0.172 | 0.448 |
| itemitem | 0.067 | 0.025 | 0.162 | 0.855 |
| rules | 0.156 | 0.043 | 0.051 | 0.914 |
| social | 0.111 | 0.025 | 0.081 | 0.894 |
| popularity | 0.400 | 0.102 | 0.069 | 0.811 |
| blend | 0.356 | 0.105 | 0.096 | 0.794 |
| blend @ 0 saves | 0.262 | 0.072 | – | – |
| popularity (global) @ 0 saves | 0.092 | 0.019 | – | – |
| blend @ 1 saves | 0.323 | 0.091 | – | – |
| popularity (global) @ 1 saves | 0.092 | 0.019 | – | – |
| blend @ 3 saves | 0.292 | 0.086 | – | – |
| popularity (global) @ 3 saves | 0.092 | 0.019 | – | – |
| blend @ 5 saves | 0.354 | 0.100 | – | – |
| popularity (global) @ 5 saves | 0.092 | 0.019 | – | – |
| leave-one-out: random | 0.000 | 0.000 | 0.336 | 0.927 |
| leave-one-out: popularity (global) | 0.091 | 0.043 | 0.007 | 0.941 |
| leave-one-out: blend | 0.164 | 0.099 | 0.110 | 0.798 |

## search

git `903216f` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T03:47:51+00:00

| panel | method | ndcg@10 | mrr | recall@10 | recall@50 | queries |
|---|---|---|---|---|---|---|
| Papers | BM25 only | 0.449 | 0.631 | 0.305 | 0.753 | 30 |
| Papers | Dense only | 0.655 | 0.867 | 0.447 | 0.858 | 30 |
| Papers | Hybrid (RRF) | 0.558 | 0.702 | 0.395 | 0.875 | 30 |
| Papers | Hybrid (weighted RRF, w=8.0) | 0.641 | 0.850 | 0.436 | 0.881 | 30 |
| Papers | Hybrid + PageRank (w=8.0, λ=0.0) | 0.641 | 0.850 | 0.436 | 0.881 | 30 |
| Papers | Hybrid + PageRank (λ=0.005, fixed) | 0.634 | 0.817 | 0.437 | 0.885 | 30 |
| Library | BM25 only | 0.536 | 0.637 | 0.603 | 0.864 | 29 |
| Library | Dense only | 0.720 | 0.788 | 0.816 | 0.972 | 29 |
| Library | Hybrid (w=8.0) | 0.701 | 0.763 | 0.806 | 0.972 | 29 |
| Library | + PageRank (λ=0.005) | 0.691 | 0.754 | 0.801 | 0.972 | 29 |
| Library | + save prior (μ=0.005) | 0.699 | 0.763 | 0.801 | 0.972 | 29 |
| Library | Tuned (λ=0.01, μ=0.01) | 0.680 | 0.737 | 0.804 | 0.972 | 29 |
| All four panels | API latency (ms) | – | – | – | – | – |
