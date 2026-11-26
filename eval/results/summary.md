# Evaluation summary

Regenerate with `make eval`.

## authors

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:04:50+00:00

| method | precision | recall | f1 | homonym traps kept apart (test) | homonym traps kept apart (all) |
|---|---|---|---|---|---|
| Exact normalised name (baseline) | 0.750 | 0.600 | 0.667 | 0/10 | 0/15 |
| Threshold rule (production) | 1.000 | 0.871 | 0.931 | 10/10 | 15/15 |
| Logistic regression | 1.000 | 0.986 | 0.993 | 10/10 | 15/15 |

## dedup

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:04:48+00:00

| method | precision | recall | f1 | recall_all_80 | pairs |
|---|---|---|---|---|---|
| Exact normalised title (baseline) | 0.148 | 0.449 | 0.222 | 0.525 | 210 |
| MinHash+LSH, no verification (J≥0.7) | 0.673 | 0.986 | 0.800 | 0.988 | 101 |
| MinHash+LSH + verify (production, J≥0.7) | 0.788 | 0.971 | 0.870 | 0.975 | 85 |
| MinHash+LSH + verify (best F1, J≥0.8) | 0.817 | 0.971 | 0.887 | 0.975 | 82 |

## graph

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:04:51+00:00

| graph | nodes | edges | density | communities | top PageRank |
|---|---|---|---|---|---|
| Citation (papers) | 2690 | 5734 | 0.001 | – | Quantum theory, the Church–Turing principle and the universal quantum computer |
| Member | 119 | 4019 | 0.286 | 7 | kavyakaur |

## ingest

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:34:45+00:00

| stage | objects | records | new | updated | unchanged | total_s | papers | hash |
|---|---|---|---|---|---|---|---|---|
| base (90%) | 71 | 3012 | 2752 | 0 | 260 | 82.690 | 2399 | a9f9a4b0f9d5 |
| incremental (new 10%) | 9 | 361 | 357 | 0 | 4 | 11.200 | 2673 | 9cdeefcd13d1 |
| replay (same night) | 80 | 0 | 0 | 0 | 0 | 3.130 | 2673 | 9cdeefcd13d1 |
| full reprocess | 80 | 3373 | 0 | 0 | 3373 | 7.800 | 2673 | 9cdeefcd13d1 |

## rag

git `541d638` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T13:08:01+00:00

| metric | value |
|---|---|
| Retrieval Recall@6 (test / all) | 1.000 / 0.975 |
| Abstain threshold (dev-tuned cosine) | 0.41 (production 0.41) |
| Abstention balanced acc. (test) | 1.000 |
| gemini: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 1.000 / 0.000 / 3.000 / 1.000 / 3423 |
| ollama: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 0.667 / 0.000 / 2.545 / 0.833 / 31720 |
| extractive: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 1.000 / 0.000 / – / – / 116 |
| gemini_no_retrieval: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 0.900 / – / 0.000 / – / – / 2633 |

## recs

git `541d638` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T13:03:02+00:00

| method | Hit@10 | nDCG@10 | coverage | ILD |
|---|---|---|---|---|
| random | 0.011 | 0.002 | 0.288 | 0.929 |
| popularity (global) | 0.167 | 0.048 | 0.006 | 0.919 |
| content | 0.122 | 0.028 | 0.179 | 0.442 |
| itemitem | 0.133 | 0.028 | 0.162 | 0.855 |
| rules | 0.211 | 0.060 | 0.048 | 0.918 |
| social | 0.144 | 0.047 | 0.085 | 0.909 |
| popularity | 0.456 | 0.150 | 0.069 | 0.821 |
| blend | 0.522 | 0.166 | 0.083 | 0.783 |
| blend @ 0 saves | 0.443 | 0.134 | – | – |
| popularity (global) @ 0 saves | 0.143 | 0.047 | – | – |
| blend @ 1 saves | 0.514 | 0.161 | – | – |
| popularity (global) @ 1 saves | 0.143 | 0.047 | – | – |
| blend @ 3 saves | 0.543 | 0.168 | – | – |
| popularity (global) @ 3 saves | 0.143 | 0.047 | – | – |
| blend @ 5 saves | 0.557 | 0.170 | – | – |
| popularity (global) @ 5 saves | 0.143 | 0.047 | – | – |
| leave-one-out: random | 0.009 | 0.003 | 0.333 | 0.923 |
| leave-one-out: popularity (global) | 0.055 | 0.032 | 0.006 | 0.937 |
| leave-one-out: blend | 0.227 | 0.126 | 0.089 | 0.768 |

## search

git `541d638` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T13:02:56+00:00

| panel | method | ndcg@10 | mrr | recall@10 | recall@50 | queries |
|---|---|---|---|---|---|---|
| Papers | BM25 only | 0.445 | 0.631 | 0.302 | 0.747 | 30 |
| Papers | Dense only | 0.652 | 0.867 | 0.446 | 0.849 | 30 |
| Papers | Hybrid (RRF) | 0.554 | 0.719 | 0.392 | 0.865 | 30 |
| Papers | Hybrid (weighted RRF, w=8.0) | 0.637 | 0.850 | 0.433 | 0.870 | 30 |
| Papers | Hybrid + PageRank (w=8.0, λ=0.0) | 0.637 | 0.850 | 0.433 | 0.870 | 30 |
| Papers | Hybrid + PageRank (λ=0.005, fixed) | 0.632 | 0.817 | 0.436 | 0.869 | 30 |
| Library | BM25 only | 0.538 | 0.635 | 0.619 | 0.873 | 29 |
| Library | Dense only | 0.717 | 0.837 | 0.765 | 0.977 | 29 |
| Library | Hybrid (w=8.0) | 0.710 | 0.805 | 0.779 | 0.977 | 29 |
| Library | + PageRank (λ=0.005) | 0.687 | 0.776 | 0.762 | 0.977 | 29 |
| Library | + save prior (μ=0.005) | 0.719 | 0.822 | 0.779 | 0.977 | 29 |
| Library | Tuned (λ=0.001, μ=0.01) | 0.693 | 0.782 | 0.766 | 0.977 | 29 |
| All four panels | API latency (ms) | – | – | – | – | – |

## sketches

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:04:59+00:00

| sketch | keys | mean_abs_error | mean_rel_error | top1pct_rel_error | within_eps_N | bytes | exact_bytes |
|---|---|---|---|---|---|---|---|
| Count-Min 5x28 per topic-day (ε=0.0971) | 4394 | 551.590 | 235.534 | 34.408 | 1.000 | 1120 | 613576 |
| Count-Min 5x136 per topic-day (ε=0.0200) | 4394 | 96.460 | 41.176 | 5.924 | 1.000 | 5440 | 613576 |
| Count-Min 5x272 per topic-day (ε=0.0100) | 4394 | 41.970 | 17.895 | 2.601 | 1.000 | 10880 | 613576 |
| Count-Min 5x1088 per topic-day (ε=0.0025) | 4394 | 5.760 | 2.437 | 0.390 | 1.000 | 43520 | 613576 |
| Count-Min 5x2176 per topic-day (ε=0.0012) | 4394 | 1.450 | 0.603 | 0.102 | 1.000 | 87040 | 613576 |
| Count-Min 5x4352 per topic-day (ε=0.0006) | 4394 | 0.210 | 0.093 | 0.021 | 1.000 | 174080 | 613576 |
| Count-Min 5x272 per topic (ε=0.0100) | 38 | 0.000 | 0.000 | 0.000 | 1.000 | 10880 | 4838 |
| HyperLogLog p=6 (distinct members per topic) | 38 | – | 0.095 | – | – | 2432 | 142296 |
| HyperLogLog p=8 (distinct members per topic) | 38 | – | 0.049 | – | – | 9728 | 142296 |
| HyperLogLog p=10 (distinct members per topic) | 38 | – | 0.021 | – | – | 38912 | 142296 |
| HyperLogLog p=12 (distinct members per topic) | 38 | – | 0.010 | – | – | 155648 | 142296 |

## spam

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:05:02+00:00

| method | split | precision | recall | f1 | roc_auc | pr_auc | flagged |
|---|---|---|---|---|---|---|---|
| Rules (baseline) | test | 0.500 | 1.000 | 0.667 | 0.973 | 0.625 | 8 |
| Isolation Forest (dev threshold 0.551) | test | 1.000 | 0.750 | 0.857 | 0.991 | 0.917 | 3 |
| Rules (baseline) | all | 0.571 | 1.000 | 0.727 | 0.980 | 0.679 | 14 |
| Isolation Forest (production ≥ 0.5) | all | 0.571 | 1.000 | 0.727 | 0.995 | 0.958 | 14 |
| IForest without rate features | all | 0.533 | 1.000 | 0.696 | 0.993 | 0.920 | 15 |
| IForest without content features | all | 0.444 | 1.000 | 0.615 | 0.992 | 0.913 | 18 |
| IForest without social features | all | 0.278 | 0.625 | 0.385 | 0.931 | 0.727 | 18 |
| IForest without profile features | all | 0.500 | 1.000 | 0.667 | 0.989 | 0.896 | 16 |

## spikes

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:04:58+00:00

| method | precision | recall | delay_days | false_alarms_per_month | episodes |
|---|---|---|---|---|---|
| Fixed threshold (baseline) | 0.056 | 1.000 | 2.000 | 15.220 | 90 |
| z-score (production) | 0.167 | 1.000 | 2.000 | 4.480 | 30 |
| EWMA control chart | 0.300 | 1.000 | 2.000 | 2.510 | 20 |
| Fixed threshold on raw event counts | 0.096 | 1.000 | 1.400 | 11.820 | 73 |
| z-score on raw event counts | 0.034 | 1.000 | 0.800 | 25.250 | 146 |
| EWMA control chart on raw event counts | 0.056 | 1.000 | 1.000 | 15.220 | 90 |

## topics

git `036156e` · corpus `9cdeefcd13d1` · seed 42 · 2026-11-26T06:32:58+00:00

| grouping | silhouette | ARI vs schools |
|---|---|---|
| Ward k=8 (coarse, cluster_l1) | 0.099 | 0.530 |
| Ward k=15 (fine, cluster_l2) | 0.136 | 0.331 |
| Schools (reference) | 0.075 | 1.000 |
