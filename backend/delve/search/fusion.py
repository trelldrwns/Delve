"""Reciprocal rank fusion plus a graph-score boost (MAIN_PROMPT §8.1 steps 3-4).

rrf   = sum over lists of w / (k + rank), k = 60, rank starting at 1, w = the list's weight
        (1 for BM25; the dense weight is tuned on the dev queries, plain RRF is w = 1 for both)
final = rrf + lam * boost + mu * prior

`boost` is the PageRank percentile in [0, 1]; `prior` is the Library save-count prior in [0, 1].
Only items that one of the retrievers found are scored: the boost reorders, it never adds.
"""

from collections.abc import Hashable, Sequence
from dataclasses import asdict, dataclass

RRF_K = 60


@dataclass
class Hit:
    id: Hashable
    final: float
    bm25_rank: int | None
    dense_rank: int | None
    rrf: float
    boost: float
    prior: float

    def explain(self) -> dict:
        d = asdict(self)
        d.pop("id")
        return d


def rrf(
    *rankings: Sequence[Hashable], k: int = RRF_K, weights: Sequence[float] | None = None
) -> dict[Hashable, float]:
    scores: dict[Hashable, float] = {}
    for ranking, w in zip(rankings, weights or [1.0] * len(rankings), strict=True):
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + w / (k + rank)
    return scores


def fuse(
    bm25: Sequence[Hashable],
    dense: Sequence[Hashable],
    boost: dict | None = None,
    lam: float = 0.0,
    prior: dict | None = None,
    mu: float = 0.0,
    dense_weight: float = 1.0,
) -> list[Hit]:
    boost, prior = boost or {}, prior or {}
    b_rank = {x: r for r, x in enumerate(bm25, start=1)}
    d_rank = {x: r for r, x in enumerate(dense, start=1)}
    hits = []
    for item, s in rrf(bm25, dense, weights=(1.0, dense_weight)).items():
        g, p = boost.get(item) or 0.0, prior.get(item) or 0.0
        hits.append(Hit(item, s + lam * g + mu * p, b_rank.get(item), d_rank.get(item), s, g, p))
    hits.sort(key=lambda h: (-h.final, str(h.id)))  # id tiebreak keeps results deterministic
    return hits
