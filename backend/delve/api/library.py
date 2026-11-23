"""Library: saves with private notes, collections, add by identifier, Chanakya library (F3).

"Saved" is every paper with at least one save row: collection_id NULL (unfiled) or one row per
collection it is filed in. A paper never drops out of Saved by leaving a collection: its last row
becomes unfiled instead. Notes live on their row and are only ever returned to their owner."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from delve.api.common import (
    Page,
    PaperCard,
    canonical_paper,
    log_event,
    offset,
    page,
    paper_cards,
    refresh_save_count,
)
from delve.api.users import CollectionOut, collection_outs
from delve.core import ratelimit
from delve.core.deps import CurrentUser, Db
from delve.core.errors import ApiError
from delve.db.models import Collection, Paper, PaperTopic, Save, School, Topic, User
from delve.ingest.resolver import ResolveError, resolve_identifier

router = APIRouter(prefix="/library", tags=["library"])


class SavedItem(BaseModel):
    save_id: uuid.UUID
    paper: PaperCard
    note: str | None
    saved_at: datetime
    collection_ids: list[uuid.UUID]


class SaveIn(BaseModel):
    paper_id: uuid.UUID
    collection_id: uuid.UUID | None = None
    note: str | None = Field(None, max_length=5000)


class NoteIn(BaseModel):
    note: str | None = Field(None, max_length=5000)


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(None, max_length=500)
    is_private: bool = True


class CollectionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    description: str | None = Field(None, max_length=500)
    is_private: bool | None = None


class CollectionDetail(BaseModel):
    collection: CollectionOut
    items: list[SavedItem]
    is_mine: bool


class ResolveIn(BaseModel):
    input: str = Field(min_length=3, max_length=2000)


class ChanakyaItem(BaseModel):
    paper: PaperCard
    saved_by: int
    recent_saves: int
    last_saved_at: datetime


def saved_items(db: Db, rows: list[Save], me: CurrentUser, show_notes: bool) -> list[SavedItem]:
    papers = {
        p.id: p for p in db.scalars(select(Paper).where(Paper.id.in_({r.paper_id for r in rows})))
    }
    cards = {c.id: c for c in paper_cards(db, list(papers.values()), me)}
    cols: dict[uuid.UUID, list[uuid.UUID]] = {}
    for pid, cid in db.execute(
        select(Save.paper_id, Save.collection_id).where(
            Save.user_id == me.id,
            Save.paper_id.in_(list(papers)),
            Save.collection_id.isnot(None),
        )
    ):
        cols.setdefault(pid, []).append(cid)
    return [
        SavedItem(
            save_id=r.id,
            paper=cards[r.paper_id],
            note=r.note if show_notes else None,  # notes are private to their owner
            saved_at=r.created_at,
            collection_ids=cols.get(r.paper_id, []),
        )
        for r in rows
        if r.paper_id in cards
    ]


def my_collection(db: Db, me: CurrentUser, cid: uuid.UUID) -> Collection:
    c = db.get(Collection, cid)
    if not c or c.user_id != me.id:
        raise ApiError(404, "Collection not found.")
    return c


# ---------- saves ----------


def primary_rows(db: Db, me: CurrentUser) -> list[Save]:
    """One row per saved paper (the unfiled one if any, else the first filing), newest first.
    shortcut: loads all of a member's saves (tens to hundreds); page in SQL if libraries grow."""
    best: dict[uuid.UUID, Save] = {}
    for r in db.scalars(
        select(Save)
        .where(Save.user_id == me.id)
        .order_by(Save.collection_id.is_(None).desc(), Save.created_at, Save.id)
    ):
        best.setdefault(r.paper_id, r)
    return sorted(best.values(), key=lambda r: (r.created_at, str(r.id)), reverse=True)


@router.get("/saves")
def list_saves(db: Db, me: CurrentUser, cursor: str | None = None) -> Page[SavedItem]:
    start = offset(cursor)
    rows = primary_rows(db, me)[start : start + 21]
    return Page[SavedItem](**page(saved_items(db, rows, me, True), start))


@router.post("/saves", status_code=201)
def save(body: SaveIn, request: Request, db: Db, me: CurrentUser) -> SavedItem:
    """Save to the library (idempotent) and optionally file into a collection, with a note."""
    paper = canonical_paper(db, body.paper_id)
    if body.collection_id:
        my_collection(db, me, body.collection_id)
    had = db.scalar(select(func.count()).where(Save.user_id == me.id, Save.paper_id == paper.id))
    if body.collection_id or not had:
        db.execute(
            insert(Save)
            .values(user_id=me.id, paper_id=paper.id, collection_id=body.collection_id)
            .on_conflict_do_nothing()
        )
    mine = select(Save).where(Save.user_id == me.id, Save.paper_id == paper.id)
    if body.collection_id:
        row = db.scalar(mine.where(Save.collection_id == body.collection_id))
    else:
        row = next(r for r in primary_rows(db, me) if r.paper_id == paper.id)
    if body.note is not None:
        row.note = body.note.strip() or None
    if not had:
        log_event(db, request, me, "save", "paper", paper.id)
    refresh_save_count(db, paper.id)
    db.commit()
    return saved_items(db, [row], me, True)[0]


@router.patch("/saves/{save_id}")
def edit_note(save_id: uuid.UUID, body: NoteIn, db: Db, me: CurrentUser) -> SavedItem:
    row = db.get(Save, save_id)
    if not row or row.user_id != me.id:
        raise ApiError(404, "Save not found.")
    row.note = (body.note or "").strip() or None
    db.commit()
    return saved_items(db, [row], me, True)[0]


@router.delete("/papers/{paper_id}", status_code=204)
def unsave(
    paper_id: uuid.UUID,
    request: Request,
    db: Db,
    me: CurrentUser,
    collection_id: uuid.UUID | None = None,
) -> None:
    """Without collection_id: remove the paper from the library (and every collection).
    With it: take the paper out of that collection only; it stays in Saved."""
    mine = (Save.user_id == me.id, Save.paper_id == paper_id)
    if collection_id:
        _unfile(
            db, list(db.scalars(select(Save).where(*mine, Save.collection_id == collection_id)))
        )
    elif db.execute(delete(Save).where(*mine)).rowcount:
        log_event(db, request, me, "unsave", "paper", paper_id)
    if db.get(Paper, paper_id):
        refresh_save_count(db, paper_id)
    db.commit()


def _unfile(db: Db, rows: list[Save]) -> None:
    """Take rows out of their collection: delete if the paper has another row, else unfile."""
    for r in rows:
        others = db.scalar(
            select(func.count()).where(
                Save.user_id == r.user_id, Save.paper_id == r.paper_id, Save.id != r.id
            )
        )
        if others:
            db.delete(r)
        else:
            r.collection_id = None
    db.flush()


# ---------- collections ----------


@router.get("/collections")
def my_collections(db: Db, me: CurrentUser) -> list[CollectionOut]:
    cols = db.scalars(
        select(Collection).where(Collection.user_id == me.id).order_by(Collection.created_at.desc())
    ).all()
    return collection_outs(db, list(cols))


@router.post("/collections", status_code=201)
def create_collection(body: CollectionIn, db: Db, me: CurrentUser) -> CollectionOut:
    c = Collection(
        user_id=me.id,
        name=body.name.strip(),
        description=(body.description or "").strip() or None,
        is_private=body.is_private,
    )
    db.add(c)
    db.commit()
    return collection_outs(db, [c])[0]


@router.get("/collections/{cid}")
def get_collection(cid: uuid.UUID, db: Db, me: CurrentUser) -> CollectionDetail:
    c = db.get(Collection, cid)
    mine = c is not None and c.user_id == me.id
    if not c or (c.is_private and not mine):
        raise ApiError(404, "Collection not found.")
    rows = db.scalars(
        select(Save).where(Save.collection_id == c.id).order_by(Save.created_at.desc())
    ).all()
    # card save state is the viewer's; notes only for the owner
    items = saved_items(db, list(rows), me, mine) if rows else []
    return CollectionDetail(collection=collection_outs(db, [c])[0], items=items, is_mine=mine)


@router.patch("/collections/{cid}")
def update_collection(
    cid: uuid.UUID, body: CollectionPatch, db: Db, me: CurrentUser
) -> CollectionOut:
    c = my_collection(db, me, cid)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(c, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return collection_outs(db, [c])[0]


@router.delete("/collections/{cid}", status_code=204)
def delete_collection(cid: uuid.UUID, db: Db, me: CurrentUser) -> None:
    """Papers stay in Saved; only their filing in this collection goes."""
    c = my_collection(db, me, cid)
    _unfile(db, list(db.scalars(select(Save).where(Save.collection_id == c.id))))
    db.delete(c)
    db.commit()


# ---------- add by identifier ----------


@router.post("/resolve")
def resolve(body: ResolveIn, db: Db, me: CurrentUser) -> PaperCard:
    ratelimit.check("resolve", str(me.id), limit=30, per_seconds=3600)
    try:
        paper = resolve_identifier(db, body.input)
    except ResolveError as e:
        db.rollback()
        raise ApiError(422, str(e)) from None
    return paper_cards(db, [paper], me)[0]


# ---------- Chanakya library ----------


@router.get("/chanakya")
def chanakya_library(
    db: Db,
    me: CurrentUser,
    sort: Literal["saved", "recent", "trending"] = "saved",
    school: str | None = None,
    topic: str | None = None,
    cursor: str | None = None,
) -> Page[ChanakyaItem]:
    """Every item members saved, with "saved by N members" (within the school filter if set)."""
    start = offset(cursor)
    since = datetime.now(UTC) - timedelta(days=14)
    n = func.count(func.distinct(Save.user_id)).label("n")
    recent = func.count(func.distinct(Save.user_id)).filter(Save.created_at >= since).label("r")
    last = func.max(Save.created_at).label("last")
    q = select(Save.paper_id, n, recent, last).join(Paper, Paper.id == Save.paper_id)
    q = q.where(Paper.canonical)
    if school:
        q = q.join(User, User.id == Save.user_id).join(School, School.id == User.school_id)
        q = q.where(School.slug == school)
    if topic:
        q = q.where(
            Save.paper_id.in_(
                select(PaperTopic.paper_id)
                .join(Topic, Topic.id == PaperTopic.topic_id)
                .where(Topic.slug == topic)
            )
        )
    q = q.group_by(Save.paper_id)
    order = {
        "saved": (n.desc(), last.desc()),
        "recent": (last.desc(),),
        "trending": (recent.desc(), n.desc()),
    }
    rows = db.execute(q.order_by(*order[sort], Save.paper_id).offset(start).limit(21)).all()
    papers = {p.id: p for p in db.scalars(select(Paper).where(Paper.id.in_([r[0] for r in rows])))}
    cards = {c.id: c for c in paper_cards(db, list(papers.values()), me)}
    items = [
        ChanakyaItem(paper=cards[pid], saved_by=cnt, recent_saves=rc, last_saved_at=ts)
        for pid, cnt, rc, ts in rows
    ]
    return Page[ChanakyaItem](**page(items, start))
