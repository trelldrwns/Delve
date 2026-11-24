"""Embeddings for the social panels: post text and member interest text (bio, free-text
interests, declared topic names). New posts and profile edits embed inline; the job fills the rest
(synthetic rows are bulk-inserted without vectors)."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.db.models import Post, Topic, User, UserTopic
from delve.text import embeddings

log = logging.getLogger("delve.search.embed")
BATCH = 256


def post_text(p: Post) -> str:
    return " ".join(x for x in (p.title, p.body) if x)[:2000]


def user_text(db: Session, u: User) -> str | None:
    topics = db.scalars(
        select(Topic.name)
        .join(UserTopic, UserTopic.topic_id == Topic.id)
        .where(UserTopic.user_id == u.id)
        .distinct()
        .order_by(Topic.name)
    ).all()
    parts = [u.bio, u.interests_text, ", ".join(topics)]
    s = " ".join(p for p in parts if p)
    return s or None


def embed_user(db: Session, u: User) -> None:
    s = user_text(db, u)
    u.interest_embedding = embeddings.embed([s])[0] if s else None


def embed_missing_posts(db: Session) -> int:
    n = 0
    while posts := db.scalars(
        select(Post).where(Post.embedding.is_(None)).order_by(Post.id).limit(BATCH)
    ).all():
        for p, v in zip(posts, embeddings.embed([post_text(p) for p in posts]), strict=True):
            p.embedding = v
        db.commit()
        n += len(posts)
    return n


def embed_missing_users(db: Session) -> int:
    """Members with interest text but no vector. Members with nothing to embed stay NULL."""
    users = db.scalars(
        select(User).where(User.interest_embedding.is_(None)).order_by(User.id)
    ).all()
    todo = [(u, s) for u in users if (s := user_text(db, u))]
    for i in range(0, len(todo), BATCH):
        part = todo[i : i + BATCH]
        for (u, _), v in zip(part, embeddings.embed([s for _, s in part]), strict=True):
            u.interest_embedding = v
    db.commit()
    return len(todo)
