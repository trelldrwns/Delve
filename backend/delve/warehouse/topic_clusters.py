"""Hierarchical topic clusters for `dim_topic` (MAIN_PROMPT §8.8, Topics page).

Topic vector = centroid of the unit embeddings of the topic's canonical papers (`paper_topics`)
and visible posts (`post_topics`); a topic with neither falls back to its name embedding.
Agglomerative Ward linkage on the unit centroids (Euclidean on unit vectors ranks like cosine).
Two cuts: `cluster_l1` (coarse) is the k in L1_K with the best silhouette, `cluster_l2`
(fine) the best k in L2_K above it. Silhouette uses the same Euclidean distance as Ward.
"""

import uuid

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.metrics import silhouette_samples, silhouette_score
from sqlalchemy import text
from sqlalchemy.orm import Session

L1_K = range(2, 9)
L2_K = range(9, 17)

_MEMBERS = """
select pt.topic_id, p.embedding from paper_topics pt join papers p on p.id = pt.paper_id
where p.canonical and p.embedding is not null
union all
select pt.topic_id, p.embedding from post_topics pt join posts p on p.id = pt.post_id
where not p.is_hidden and p.embedding is not null
"""


def _unit(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(n == 0, 1, n)


def topic_vectors(db: Session) -> tuple[list[dict], np.ndarray]:
    """Topics (id, slug, name, n items) in slug order, and their unit centroid vectors."""
    topics = [
        dict(r._mapping)
        for r in db.execute(text("select id, slug, name, embedding from topics order by slug"))
    ]
    sums: dict[uuid.UUID, np.ndarray] = {}
    counts: dict[uuid.UUID, int] = {}
    for tid, emb in db.execute(text(_MEMBERS)):
        v = _unit(np.asarray(_vec(emb), dtype=np.float64))
        sums[tid] = sums.get(tid, 0) + v
        counts[tid] = counts.get(tid, 0) + 1
    rows, vecs = [], []
    for t in topics:
        v = sums.get(t["id"])
        if v is None and t["embedding"] is None:
            continue  # nothing to place it by (no items, no name embedding yet)
        vecs.append(_unit(v if v is not None else np.asarray(_vec(t["embedding"]), float)))
        rows.append({"id": t["id"], "slug": t["slug"], "name": t["name"],
                     "items": counts.get(t["id"], 0)})  # fmt: skip
    return rows, np.array(vecs)


def _vec(e) -> list[float]:
    """pgvector comes back as a numpy array (ORM) or a '[..]' string (raw SQL text())."""
    return [float(x) for x in e.strip("[]").split(",")] if isinstance(e, str) else list(e)


def _best_k(z: np.ndarray, x: np.ndarray, ks: range) -> tuple[int, dict[int, float]]:
    scores = {}
    for k in ks:
        if 2 <= k < len(x):
            labels = fcluster(z, k, criterion="maxclust")
            if len(set(labels)) > 1:
                scores[k] = float(silhouette_score(x, labels))
    if not scores:
        return 1, {}
    return max(scores, key=lambda k: (scores[k], -k)), scores


def _labels(rows: list[dict], x: np.ndarray, assign: np.ndarray) -> dict[int, str]:
    """A cluster is named after the topic nearest its centroid, plus how many others it holds."""
    out = {}
    for c in sorted(set(assign.tolist())):
        idx = np.flatnonzero(assign == c)
        centre = _unit(x[idx].mean(axis=0))
        lead = idx[int(np.argmax(x[idx] @ centre))]
        out[c] = rows[lead]["name"] + (f" +{len(idx) - 1}" if len(idx) > 1 else "")
    return out


def cluster(db: Session) -> dict:
    """Assignments per topic, the linkage matrix and the silhouette scores per k."""
    rows, x = topic_vectors(db)
    if len(rows) < 3:
        return {"topics": [{**r, "cluster_l1": 1, "cluster_l2": 1, "cluster_l1_label": r["name"],
                            "cluster_l2_label": r["name"], "silhouette": None} for r in rows],
                "linkage": [], "k_l1": 1, "k_l2": 1, "silhouette_l1": None,
                "silhouette_l2": None, "scores": {}}  # fmt: skip
    z = linkage(x, method="ward")
    k1, s1 = _best_k(z, x, L1_K)
    k2, s2 = _best_k(z, x, range(max(L2_K.start, k1 + 1), L2_K.stop))
    a1 = fcluster(z, k1, criterion="maxclust")
    a2 = fcluster(z, k2, criterion="maxclust") if k2 > 1 else a1
    per_topic = silhouette_samples(x, a1) if k1 > 1 else np.zeros(len(rows))
    n1, n2 = _labels(rows, x, a1), _labels(rows, x, a2)
    topics = [
        {**r, "cluster_l1": int(a1[i]), "cluster_l2": int(a2[i]),
         "cluster_l1_label": n1[int(a1[i])], "cluster_l2_label": n2[int(a2[i])],
         "silhouette": float(per_topic[i])}
        for i, r in enumerate(rows)
    ]  # fmt: skip
    return {
        "topics": topics,
        "linkage": [[int(a), int(b), float(d), int(n)] for a, b, d, n in z],
        "k_l1": k1,
        "k_l2": k2,
        "silhouette_l1": s1.get(k1),
        "silhouette_l2": s2.get(k2),
        "scores": {str(k): v for k, v in sorted((s1 | s2).items())},
    }
