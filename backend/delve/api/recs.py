"""Recommendations (F6): papers with reasons, people with reasons.

Papers come from `recs_cache` (nightly job) while it is fresh; after the member saves something
newer than the cache, or finishes onboarding, they are recomputed online against the shared World
(cached in this process for WORLD_TTL seconds) plus the member's own saves read now.
Post recommendations reach members through the For you feed (`api/posts.py::for_you`).
"""

import threading
import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from delve.api.common import PaperCard, paper_cards
from delve.api.users import PersonOut, recommended_people
from delve.core.deps import CurrentUser, Db
from delve.db.models import Paper, RecsCache, Save
from delve.recs import papers as recs
from delve.recs.job import K_PAPERS, paper_items, upsert_cache

router = APIRouter(prefix="/recs", tags=["recs"])
WORLD_TTL = 600.0

_world: tuple[recs.World, float] | None = None
_lock = threading.Lock()


def world(db: Db) -> recs.World:
    global _world
    with _lock:
        if _world is None or time.monotonic() - _world[1] > WORLD_TTL:
            _world = (recs.build(db, recs.load_saves(db), datetime.now(UTC)), time.monotonic())
        return _world[0]


class RecPaper(BaseModel):
    paper: PaperCard
    reason: str


@router.get("/papers")
def rec_papers(db: Db, me: CurrentUser, limit: int = Query(10, ge=1, le=50)) -> list[RecPaper]:
    row = db.get(RecsCache, (me.id, "papers"))
    last_save = db.scalar(select(func.max(Save.created_at)).where(Save.user_id == me.id))
    stale = (
        row is None
        or (last_save is not None and last_save > row.computed_at)
        or (me.onboarded_at is not None and me.onboarded_at > row.computed_at)
    )
    if stale:
        w = world(db)
        items = paper_items(recs.recommend(w, recs.fresh_user(db, w, me.id), K_PAPERS))
        upsert_cache(db, [{"user_id": me.id, "kind": "papers", "items": items}])
        db.commit()
    else:
        items = row.items
    saved = set(db.scalars(select(Save.paper_id).where(Save.user_id == me.id)))
    items = [i for i in items if uuid.UUID(i["id"]) not in saved][:limit]
    ids = [uuid.UUID(i["id"]) for i in items]
    found = {p.id: p for p in db.scalars(select(Paper).where(Paper.id.in_(ids), Paper.canonical))}
    keep = [(i, found[pid]) for i, pid in zip(items, ids, strict=True) if pid in found]
    cards = paper_cards(db, [p for _, p in keep], me)
    return [RecPaper(paper=c, reason=i["reason"]) for (i, _), c in zip(keep, cards, strict=True)]


@router.get("/people")
def rec_people(db: Db, me: CurrentUser, limit: int = Query(10, ge=1, le=30)) -> list[PersonOut]:
    return recommended_people(db, me, None, limit)
