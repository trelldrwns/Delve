"""Shared response shapes and helpers for the social and library routers (F1-F3)."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from fastapi import Request
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import Insert
from sqlalchemy.orm import Session

from delve.core.errors import ApiError
from delve.db.models import (
    Event,
    Notification,
    Paper,
    PaperAuthor,
    PaperSource,
    Post,
    PostAttachment,
    PostTopic,
    Save,
    School,
    Topic,
    User,
    Vote,
)

PAGE = 20


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def offset(cursor: str | None) -> int:
    # shortcut: offset cursors can skip/repeat rows when new posts land mid-scroll;
    # switch to keyset (created_at, id) cursors if that shows up in use
    try:
        return max(0, int(cursor or 0))
    except ValueError:
        raise ApiError(400, "Invalid cursor.") from None


def page(items: list, start: int, limit: int = PAGE) -> dict:
    """`items` was fetched with limit + 1 rows, so an extra row means there is a next page."""
    more = len(items) > limit
    return {"items": items[:limit], "next_cursor": str(start + limit) if more else None}


# ---------- people ----------


class UserBrief(BaseModel):
    id: uuid.UUID
    name: str
    handle: str
    role: str
    school: str | None
    avatar_url: str | None


def school_names(db: Session) -> dict[uuid.UUID, str]:
    return dict(db.execute(select(School.id, School.name)).tuples().all())


def briefs(db: Session, users: Sequence[User]) -> list[UserBrief]:
    names = school_names(db) if users else {}
    return [
        UserBrief(
            id=u.id,
            name=u.name,
            handle=u.handle,
            role=u.role,
            school=names.get(u.school_id) if u.school_id else None,
            avatar_url=u.avatar_url,
        )
        for u in users
    ]


def brief_map(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, UserBrief]:
    users = db.scalars(select(User).where(User.id.in_(ids))).all() if ids else []
    return {b.id: b for b in briefs(db, users)}


# ---------- topics ----------


class TopicBrief(BaseModel):
    id: uuid.UUID
    slug: str
    name: str


def topic_map(db: Session, post_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[TopicBrief]]:
    out: dict[uuid.UUID, list[TopicBrief]] = defaultdict(list)
    if post_ids:
        rows = db.execute(
            select(PostTopic.post_id, Topic.id, Topic.slug, Topic.name)
            .join(Topic, Topic.id == PostTopic.topic_id)
            .where(PostTopic.post_id.in_(post_ids))
            .order_by(Topic.name)
        )
        for pid, tid, slug, name in rows:
            out[pid].append(TopicBrief(id=tid, slug=slug, name=name))
    return out


# ---------- papers ----------


class PaperCard(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    authors: list[str]
    author_count: int
    venue: str | None
    year: int | None
    url: str | None
    sources: list[str]
    save_count: int
    saved: bool


def paper_cards(db: Session, papers: Sequence[Paper], me: User | None) -> list[PaperCard]:
    """Cards in the given order: first 3 author names, every source, and the viewer's save state."""
    ids = [p.id for p in papers]
    if not ids:
        return []
    authors: dict[uuid.UUID, list[str]] = defaultdict(list)
    for pid, name in db.execute(
        select(PaperAuthor.paper_id, PaperAuthor.raw_name)
        .where(PaperAuthor.paper_id.in_(ids))
        .order_by(PaperAuthor.paper_id, PaperAuthor.position)
    ):
        authors[pid].append(name)
    sources: dict[uuid.UUID, set[str]] = defaultdict(set)
    for pid, src in db.execute(
        select(PaperSource.paper_id, PaperSource.source).where(PaperSource.paper_id.in_(ids))
    ):
        sources[pid].add(src)
    saved = (
        set(db.scalars(select(Save.paper_id).where(Save.user_id == me.id, Save.paper_id.in_(ids))))
        if me
        else set()
    )
    order = ("openalex", "arxiv", "semantic_scholar", "rss", "user")
    return [
        PaperCard(
            id=p.id,
            kind=p.kind,
            title=p.title,
            authors=authors[p.id][:3],
            author_count=len(authors[p.id]),
            venue=p.venue,
            year=p.year,
            url=p.url,
            sources=[s for s in order if s in sources[p.id]],
            save_count=p.save_count,
            saved=p.id in saved,
        )
        for p in papers
    ]


def canonical_paper(db: Session, paper_id: uuid.UUID) -> Paper:
    """A merged duplicate resolves to its canonical record."""
    p = db.get(Paper, paper_id)
    seen = 0
    while p is not None and p.merged_into and seen < 5:
        p, seen = db.get(Paper, p.merged_into), seen + 1
    if p is None:
        raise ApiError(404, "Paper not found.")
    return p


def refresh_save_count(db: Session, paper_id: uuid.UUID) -> int:
    n = db.scalar(select(func.count(func.distinct(Save.user_id))).where(Save.paper_id == paper_id))
    db.get(Paper, paper_id).save_count = n or 0
    return n or 0


# ---------- posts ----------


class PostOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str | None
    body: str
    author: UserBrief
    created_at: datetime
    topics: list[TopicBrief]
    attachments: list[PaperCard]
    links: list[str]
    upvote_count: int
    comment_count: int
    voted: bool
    is_resolved: bool
    resolved_comment_id: uuid.UUID | None


def voted_ids(db: Session, me: User | None, target: str, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not me or not ids:
        return set()
    return set(
        db.scalars(
            select(Vote.target_id).where(
                Vote.user_id == me.id, Vote.target_type == target, Vote.target_id.in_(ids)
            )
        )
    )


def post_outs(db: Session, posts: Sequence[Post], me: User | None) -> list[PostOut]:
    """Batch-load everything a post row shows, preserving the input order."""
    ids = [p.id for p in posts]
    if not ids:
        return []
    authors = brief_map(db, {p.author_id for p in posts})
    topics = topic_map(db, ids)
    atts = db.execute(
        select(PostAttachment.post_id, PostAttachment.paper_id, PostAttachment.url)
        .where(PostAttachment.post_id.in_(ids))
        .order_by(PostAttachment.created_at)
    ).all()
    papers = {
        p.id: p for p in db.scalars(select(Paper).where(Paper.id.in_({a[1] for a in atts if a[1]})))
    }
    cards = {c.id: c for c in paper_cards(db, list(papers.values()), me)}
    att_cards: dict[uuid.UUID, list[PaperCard]] = defaultdict(list)
    links: dict[uuid.UUID, list[str]] = defaultdict(list)
    for pid, paper_id, url in atts:
        if paper_id and paper_id in cards:
            att_cards[pid].append(cards[paper_id])
        elif url:
            links[pid].append(url)
    voted = voted_ids(db, me, "post", ids)
    return [
        PostOut(
            id=p.id,
            type=p.type,
            title=p.title,
            body=p.body,
            author=authors[p.author_id],
            created_at=p.created_at,
            topics=topics[p.id],
            attachments=att_cards[p.id],
            links=links[p.id],
            upvote_count=p.upvote_count,
            comment_count=p.comment_count,
            voted=p.id in voted,
            is_resolved=p.is_resolved,
            resolved_comment_id=p.resolved_comment_id,
        )
        for p in posts
    ]


def visible_post(db: Session, post_id: uuid.UUID) -> Post:
    p = db.get(Post, post_id)
    if p is None or p.is_hidden:
        raise ApiError(404, "Post not found.")
    return p


# ---------- events and notifications ----------


def insert_new(db: Session, stmt: Insert) -> bool:
    """INSERT ... ON CONFLICT DO NOTHING; True if a row was added (rowcount is -1 here)."""
    return db.execute(stmt.on_conflict_do_nothing().returning(text("1"))).first() is not None


def log_event(
    db: Session,
    request: Request,
    user: User | None,
    type_: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    meta: dict | None = None,
    query: str | None = None,
) -> None:
    """Every create, view, save and vote lands in `events` (same table as the synthetic stream)."""
    db.add(
        Event(
            user_id=user.id if user else None,
            session_id=(request.headers.get("x-delve-session") or "")[:64] or None,
            type=type_,
            entity_type=entity_type,
            entity_id=entity_id,
            query=query,
            meta=meta,
        )
    )


def notify(
    db: Session,
    user_id: uuid.UUID,
    type_: str,
    actor: User,
    entity_type: str,
    entity_id: uuid.UUID,
) -> None:
    if user_id != actor.id:  # never notify yourself
        db.add(
            Notification(
                user_id=user_id,
                type=type_,
                actor_id=actor.id,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
