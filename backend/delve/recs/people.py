"""People recommendations (MAIN_PROMPT §8.5), computed online (about 120 members, a few queries).

score = 0.4 cosine(interest vectors) + 0.3 shared topics (3 or more = 1)
      + 0.2 friends of friends (followed by 3 or more of my followees = 1)
      + 0.1 same Louvain community + 0.05 same school
Left out: me, admins, members I already follow, members with a confirmed spam flag.
The largest term is the reason.
"""

import uuid

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.db.models import Flag, FollowTopic, FollowUser, Topic, User, UserTopic

W_COS, W_TOPICS, W_FOF, W_COMMUNITY, W_SCHOOL = 0.4, 0.3, 0.2, 0.1, 0.05


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def my_topics(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(db.scalars(select(UserTopic.topic_id).where(UserTopic.user_id == user_id))) | set(
        db.scalars(select(FollowTopic.topic_id).where(FollowTopic.user_id == user_id))
    )


def recommend(
    db: Session, me: User, topic_ids: list[uuid.UUID] | None = None, limit: int = 12
) -> list[tuple[uuid.UUID, str]]:
    """(user id, reason), best first. `topic_ids` overrides my stored topics (onboarding)."""
    topics = set(topic_ids) if topic_ids is not None else my_topics(db, me.id)
    edges = db.execute(select(FollowUser.follower_id, FollowUser.followee_id)).all()
    followed = {b for a, b in edges if a == me.id}
    spam = set(
        db.scalars(
            select(Flag.entity_id).where(Flag.entity_type == "user", Flag.status == "confirmed")
        )
    )
    cands = db.execute(
        select(User.id, User.name, User.school_id, User.community_id, User.interest_embedding)
        .where(User.id != me.id, User.role != "admin")
        .order_by(User.id)
    ).all()
    cands = [c for c in cands if c.id not in followed and c.id not in spam]
    if not cands:
        return []

    topic_vecs = db.scalars(select(Topic.embedding).where(Topic.id.in_(topics))).all()
    mine = [_unit(np.asarray(e, np.float32)) for e in topic_vecs if e is not None]
    v = _unit(np.mean(mine, axis=0)) if mine else np.zeros(0)
    if me.interest_embedding is not None:
        e = _unit(np.asarray(me.interest_embedding, np.float32))
        v = _unit(v + e) if len(v) else e

    their_topics: dict[uuid.UUID, set[uuid.UUID]] = {}
    for uid, tid in db.execute(select(UserTopic.user_id, UserTopic.topic_id)):
        their_topics.setdefault(uid, set()).add(tid)
    names = dict(db.execute(select(Topic.id, Topic.name)).all())
    fof: dict[uuid.UUID, list[uuid.UUID]] = {}
    for a, b in edges:
        if a in followed:
            fof.setdefault(b, []).append(a)
    who = {c.id: c.name for c in cands}
    who.update(db.execute(select(User.id, User.name).where(User.id.in_(followed))).all())

    scored = []
    for c in cands:
        cos = (
            max(0.0, float(_unit(np.asarray(c.interest_embedding, np.float32)) @ v))
            if c.interest_embedding is not None and len(v)
            else 0.0
        )
        shared = sorted((names[t] for t in their_topics.get(c.id, set()) & topics), key=str)
        via = sorted(fof.get(c.id, []), key=str)
        terms = {
            "topics": W_TOPICS * min(len(shared), 3) / 3,
            "fof": W_FOF * min(len(via), 3) / 3,
            "cos": W_COS * cos,
            "community": W_COMMUNITY
            * (me.community_id is not None and c.community_id == me.community_id),
            "school": W_SCHOOL * (me.school_id is not None and c.school_id == me.school_id),
        }
        top = max(terms, key=lambda k: terms[k])
        reason = {
            "topics": f"Also works on {shared[0]}" if shared else "",
            "fof": (f"Followed by {who.get(via[0], 'someone you follow')}" if len(via) == 1
                    else f"Followed by {len(via)} people you follow"),
            "cos": "Similar research interests",
            "community": "In your research circle",
            "school": "Also in your school",
        }[top]  # fmt: skip
        scored.append((-sum(terms.values()), str(c.id), c.id, reason))
    scored.sort()
    return [(uid, reason) for s, _, uid, reason in scored[:limit] if s < 0]
