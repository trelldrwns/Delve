"""Post recommendations for the For you feed (MAIN_PROMPT §8.5): content similarity to the
member's profile vector + engagement + a match with the member's topics, over the last 60 days.
The nightly job writes them to `recs_cache` (kind posts); `api/posts.py::for_you` merges them."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.db.models import EMBED_DIM, Post, PostTopic

WINDOW_DAYS = 60
W_CONTENT, W_ENGAGE, W_TOPIC = 0.6, 0.25, 0.15


@dataclass
class Pool:
    ids: list[uuid.UUID]
    authors: list[uuid.UUID]
    emb: np.ndarray
    engagement: np.ndarray  # [0, 1]
    topics: list[set[uuid.UUID]]


def pool(db: Session, now: datetime) -> Pool:
    rows = db.execute(
        select(Post.id, Post.author_id, Post.embedding, Post.upvote_count, Post.comment_count)
        .where(
            ~Post.is_hidden,
            Post.embedding.is_not(None),
            Post.created_at >= now - timedelta(days=WINDOW_DAYS),
        )
        .order_by(Post.id)
    ).all()
    index = {r[0]: i for i, r in enumerate(rows)}
    topics: list[set[uuid.UUID]] = [set() for _ in rows]
    for pid, tid in db.execute(select(PostTopic.post_id, PostTopic.topic_id)):
        if (i := index.get(pid)) is not None:
            topics[i].add(tid)
    emb = np.array([r[2] for r in rows], dtype=np.float32).reshape(len(rows), EMBED_DIM)
    emb /= np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-9)
    eng = np.log1p(np.array([r[3] + 0.5 * r[4] for r in rows], dtype=np.float32))
    eng = eng / eng.max() if len(eng) and eng.max() > 0 else eng
    return Pool([r[0] for r in rows], [r[1] for r in rows], emb, eng, topics)


def recommend(
    p: Pool, user_id: uuid.UUID, v: np.ndarray | None, topics: set[uuid.UUID], k: int = 50
) -> list[dict]:
    if not p.ids:
        return []
    content = np.clip(p.emb @ v, 0, None) if v is not None else np.zeros(len(p.ids))
    match = np.array([1.0 if t & topics else 0.0 for t in p.topics])
    score = W_CONTENT * content + W_ENGAGE * p.engagement + W_TOPIC * match
    order = sorted(
        (i for i in range(len(p.ids)) if p.authors[i] != user_id), key=lambda i: (-score[i], i)
    )
    return [{"id": str(p.ids[i]), "score": round(float(score[i]), 4)} for i in order[:k]]
