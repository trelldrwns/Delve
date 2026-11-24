"""BM25 over one panel's documents: `bm25s` (Lucene variant, k1 1.5, b 0.75), English
stopwords and the Snowball stemmer, so "networks" matches "network"."""

from collections.abc import Hashable, Sequence

import bm25s
import numpy as np
import Stemmer

_STEMMER = Stemmer.Stemmer("english")


def tokenize(texts: Sequence[str]) -> list[list[str]]:
    return bm25s.tokenize(
        list(texts), stopwords="en", stemmer=_STEMMER, return_ids=False, show_progress=False
    )


class Bm25Index:
    def __init__(self, ids: Sequence[Hashable], texts: Sequence[str]) -> None:
        self.ids = list(ids)
        self.model = bm25s.BM25()
        self.vocab: set[str] = set()
        if self.ids:
            self.model.index(tokenize(texts), show_progress=False)
            self.vocab = set(self.model.vocab_dict)

    def search(
        self, query: str, k: int = 50, allowed: set | None = None
    ) -> list[tuple[Hashable, float]]:
        """Top-k (id, score) with score > 0; `allowed` restricts to a subset of ids."""
        toks = [t for t in tokenize([query])[0] if t in self.vocab]
        if not toks:
            return []
        scores = self.model.get_scores(toks)
        if allowed is not None:
            scores = np.where([i in allowed for i in self.ids], scores, 0.0)
        order = np.argsort(-scores, kind="stable")[:k]  # stable: ties keep index order
        return [(self.ids[i], float(scores[i])) for i in order if scores[i] > 0]
