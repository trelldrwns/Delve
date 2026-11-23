"""Embeddings service: sentence-transformers all-MiniLM-L6-v2 (384-d) on the CPU.

The model is downloaded once into `MODELS_DIR` (the compose `models` volume) and reused.
Vectors are L2-normalised, so cosine similarity is a dot product.
"""

import logging
import time
from functools import lru_cache

from delve.core.settings import get_settings

log = logging.getLogger("delve.embeddings")
BATCH = 64


@lru_cache
def _model():
    from sentence_transformers import SentenceTransformer  # heavy import: only when needed

    s = get_settings()
    return SentenceTransformer(s.embed_model, device="cpu", cache_folder=s.models_dir)


def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    t0 = time.perf_counter()
    vecs = _model().encode(
        texts, batch_size=BATCH, normalize_embeddings=True, show_progress_bar=False
    )
    log.info("embedded", extra={"n": len(texts), "ms": int((time.perf_counter() - t0) * 1000)})
    return vecs.tolist()
