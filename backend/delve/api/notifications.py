"""Notifications: replies, upvotes, follows, answers, trend alerts. The client polls every 30 s."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from delve.api.common import Page, UserBrief, brief_map, offset, page
from delve.core.deps import CurrentUser, Db
from delve.db.models import Notification, Post, Topic

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    actor: UserBrief | None
    entity_type: str | None
    entity_id: uuid.UUID | None
    snippet: str | None  # post title / first words, or the topic name
    link: str | None
    created_at: datetime
    read: bool


class UnreadOut(BaseModel):
    unread: int


class ReadIn(BaseModel):
    ids: list[uuid.UUID] | None = Field(None, max_length=200)  # null: mark everything read


@router.get("")
def list_notifications(db: Db, me: CurrentUser, cursor: str | None = None) -> Page[NotificationOut]:
    start = offset(cursor)
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == me.id)
        .order_by(Notification.created_at.desc(), Notification.id)
        .offset(start)
        .limit(21)
    ).all()
    actors = brief_map(db, {n.actor_id for n in rows if n.actor_id})
    post_ids = [n.entity_id for n in rows if n.entity_type == "post"]
    posts = dict(
        db.execute(
            select(Post.id, func.coalesce(Post.title, func.left(Post.body, 90))).where(
                Post.id.in_(post_ids)
            )
        )
        .tuples()
        .all()
    )
    topic_ids = [n.entity_id for n in rows if n.entity_type == "topic"]
    topics = {t.id: t for t in db.scalars(select(Topic).where(Topic.id.in_(topic_ids)))}
    items = []
    for n in rows:
        snippet = link = None
        if n.entity_type == "post" and n.entity_id in posts:
            snippet, link = posts[n.entity_id], f"/post/{n.entity_id}"
        elif n.entity_type == "topic" and n.entity_id in topics:
            snippet, link = topics[n.entity_id].name, f"/topic/{topics[n.entity_id].slug}"
        elif n.entity_type == "user" and n.actor_id in actors:
            link = f"/u/{actors[n.actor_id].handle}"
        items.append(
            NotificationOut(
                id=n.id,
                type=n.type,
                actor=actors.get(n.actor_id) if n.actor_id else None,
                entity_type=n.entity_type,
                entity_id=n.entity_id,
                snippet=snippet,
                link=link,
                created_at=n.created_at,
                read=n.read_at is not None,
            )
        )
    return Page[NotificationOut](**page(items, start))


@router.get("/unread-count")
def unread_count(db: Db, me: CurrentUser) -> UnreadOut:
    n = db.scalar(
        select(func.count()).where(Notification.user_id == me.id, Notification.read_at.is_(None))
    )
    return UnreadOut(unread=n or 0)


@router.post("/read")
def mark_read(body: ReadIn, db: Db, me: CurrentUser) -> UnreadOut:
    q = update(Notification).where(Notification.user_id == me.id, Notification.read_at.is_(None))
    if body.ids is not None:
        q = q.where(Notification.id.in_(body.ids))
    db.execute(q.values(read_at=datetime.now(UTC)))
    db.commit()
    return unread_count(db, me)
