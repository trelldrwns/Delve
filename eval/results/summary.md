# Evaluation summary

Regenerate with `make eval`.

## authors

git `7fa45a1` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T07:43:32+00:00

| method | precision | recall | f1 | homonym traps kept apart (test) | homonym traps kept apart (all) |
|---|---|---|---|---|---|
| Exact normalised name (baseline) | 0.696 | 0.457 | 0.552 | 0/10 | 0/15 |
| Threshold rule (production) | 0.984 | 0.886 | 0.932 | 10/10 | 15/15 |
| Logistic regression | 1.000 | 0.929 | 0.963 | 10/10 | 15/15 |

## dedup

git `7fa45a1` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T07:43:29+00:00

| method | precision | recall | f1 | recall_all_80 | pairs |
|---|---|---|---|---|---|
| Exact normalised title (baseline) | 0.142 | 0.441 | 0.214 | 0.525 | 212 |
| MinHash+LSH, no verification (J≥0.7) | 0.663 | 0.985 | 0.793 | 0.988 | 101 |
| MinHash+LSH + verify (production, J≥0.7) | 0.774 | 0.956 | 0.855 | 0.963 | 84 |
| MinHash+LSH + verify (best F1, J≥0.8) | 0.802 | 0.956 | 0.872 | 0.963 | 81 |

## graph

git `903216f` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T03:47:55+00:00

| graph | nodes | edges | density | communities | top PageRank |
|---|---|---|---|---|---|
| Citation (papers) | 2690 | 5732 | 0.001 | – | Quantum theory, the Church–Turing principle and the universal quantum computer |
| Member | 121 | 4014 | 0.276 | 9 | kavyakaur |

## rag

git `3bad778` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T11:49:49+00:00

| metric | value |
|---|---|
| Retrieval Recall@6 (test / all) | 1.000 / 0.975 |
| Abstain threshold (dev-tuned cosine) | 0.41 (production 0.41) |
| Abstention balanced acc. (test) | 1.000 |
| gemini: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 1.000 / 0.000 / 3.000 / 1.000 / 4604 |
| ollama: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 0.958 / 0.000 / 2.636 / 0.917 / 23487 |
| extractive: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 30 / 0 / 1.000 / 1.000 / 0.000 / – / – / 135 |
| gemini_no_retrieval: answered / errors / abstention correct / cites expected / citation errors / faithfulness / citation precision / p50 ms | 29 / 1 / 0.931 / – / 0.000 / – / – / 5156 |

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

## sketches

git `42489d0` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T08:28:16+00:00

| sketch | keys | mean_abs_error | mean_rel_error | top1pct_rel_error | within_eps_N | bytes | exact_bytes |
|---|---|---|---|---|---|---|---|
| Count-Min 5x28 per topic-day (ε=0.0971) | 4342 | 541.020 | 228.745 | 33.787 | 1.000 | 1120 | 607544 |
| Count-Min 5x136 per topic-day (ε=0.0200) | 4342 | 95.760 | 40.527 | 5.926 | 1.000 | 5440 | 607544 |
| Count-Min 5x272 per topic-day (ε=0.0100) | 4342 | 41.770 | 17.711 | 2.673 | 1.000 | 10880 | 607544 |
| Count-Min 5x1088 per topic-day (ε=0.0025) | 4342 | 5.690 | 2.372 | 0.365 | 1.000 | 43520 | 607544 |
| Count-Min 5x2176 per topic-day (ε=0.0012) | 4342 | 1.430 | 0.593 | 0.080 | 1.000 | 87040 | 607544 |
| Count-Min 5x4352 per topic-day (ε=0.0006) | 4342 | 0.220 | 0.095 | 0.013 | 1.000 | 174080 | 607544 |
| Count-Min 5x272 per topic (ε=0.0100) | 38 | 0.000 | 0.000 | 0.000 | 1.000 | 10880 | 4838 |
| HyperLogLog p=6 (distinct members per topic) | 38 | – | 0.085 | – | – | 2432 | 140371 |
| HyperLogLog p=8 (distinct members per topic) | 38 | – | 0.041 | – | – | 9728 | 140371 |
| HyperLogLog p=10 (distinct members per topic) | 38 | – | 0.015 | – | – | 38912 | 140371 |
| HyperLogLog p=12 (distinct members per topic) | 38 | – | 0.010 | – | – | 155648 | 140371 |

## spam

git `42489d0` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T08:28:21+00:00

| method | split | precision | recall | f1 | roc_auc | pr_auc | flagged |
|---|---|---|---|---|---|---|---|
| Rules (baseline) | test | 0.667 | 1.000 | 0.800 | 0.987 | 0.750 | 6 |
| Isolation Forest (dev threshold 0.547) | test | 0.800 | 1.000 | 0.889 | 0.996 | 0.950 | 5 |
| Rules (baseline) | all | 0.800 | 1.000 | 0.889 | 0.993 | 0.850 | 10 |
| Isolation Forest (production ≥ 0.5) | all | 0.571 | 1.000 | 0.727 | 0.998 | 0.970 | 14 |
| IForest without rate features | all | 0.615 | 1.000 | 0.762 | 0.991 | 0.906 | 13 |
| IForest without content features | all | 0.533 | 1.000 | 0.696 | 0.994 | 0.929 | 15 |
| IForest without social features | all | 0.462 | 0.750 | 0.571 | 0.964 | 0.785 | 13 |
| IForest without profile features | all | 0.667 | 1.000 | 0.800 | 0.995 | 0.947 | 12 |

## spikes

git `42489d0` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T08:28:15+00:00

| method | precision | recall | delay_days | false_alarms_per_month | episodes |
|---|---|---|---|---|---|
| Fixed threshold (baseline) | 0.062 | 1.000 | 0.600 | 13.690 | 81 |
| z-score (production) | 0.194 | 1.000 | 0.600 | 5.220 | 36 |
| EWMA control chart | 0.300 | 1.000 | 0.800 | 2.520 | 20 |
| Fixed threshold on raw event counts | 0.111 | 1.000 | 0.600 | 8.650 | 54 |
| z-score on raw event counts | 0.053 | 1.000 | 0.400 | 22.510 | 132 |
| EWMA control chart on raw event counts | 0.072 | 1.000 | 0.600 | 13.870 | 83 |

## topics

git `7f09b8b` · corpus `7abd75f7f6bb` · seed 42 · 2026-11-24T17:04:48+00:00

| grouping | silhouette | ARI vs schools |
|---|---|---|
| Ward k=8 (coarse, cluster_l1) | 0.101 | 0.480 |
| Ward k=14 (fine, cluster_l2) | 0.127 | 0.323 |
| Schools (reference) | 0.074 | 1.000 |
