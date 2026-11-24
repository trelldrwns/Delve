"""Checks when a member posts (MAIN_PROMPT §8.6): a rate limit and a duplicate rule. A duplicate
is still posted but lands in the admin flag queue: a person decides, not the rule."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.core import ratelimit
from delve.db.models import Flag, Post
from delve.dedup.minhash import shingles

POST_LIMIT, POST_WINDOW_S = 5, 600  # 5 posts per 10 minutes
DUP_DAYS, DUP_J = 7, 0.8


def rate(user_id) -> None:
    ratelimit.check("post", str(user_id), POST_LIMIT, POST_WINDOW_S)


def duplicate(db: Session, post: Post) -> bool:
    """Flag `post` if it is a near-copy of the author's own post from the last week. Exact
    shingle Jaccard: one member's week of posts is a handful, so no MinHash is needed."""
    mine = shingles(post.title or "", post.body)
    since = post.created_at - timedelta(days=DUP_DAYS) if post.created_at else None
    q = select(Post).where(Post.author_id == post.author_id, Post.id != post.id, ~Post.is_hidden)
    for other in db.scalars(q.where(Post.created_at >= since) if since else q):
        theirs = shingles(other.title or "", other.body)
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= DUP_J:
            label = f"Near-copy of the author's post from {other.created_at:%d %b %Y}"
            db.execute(
                insert(Flag)
                .values(
                    entity_type="post",
                    entity_id=post.id,
                    model="rules",
                    score=1.0,
                    reasons=[{"rule": "duplicates", "label": label}],
                )  # fmt: skip
                .on_conflict_do_nothing()
            )
            return True
    return False
