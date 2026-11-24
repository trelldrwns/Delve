"""Admin: the spam flag queue and trend alerts (F7). The F9 dashboard endpoints join in phase 9."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select, update

from delve.api.common import TopicBrief, UserBrief, brief_map
from delve.core.deps import AdminUser, Db
from delve.core.errors import ApiError
from delve.db.models import Comment, Flag, Post, Topic, TrendAlert
from delve.trends.job import IST

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/ping")
def ping(admin: AdminUser) -> dict:
    return {"ok": True, "admin": admin.handle}


# ---------- flag queue ----------


class FlagOut(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    model: str
    score: float
    reasons: list[dict]
    status: str
    created_at: datetime
    member: UserBrief | None  # the flagged member, or the author of a flagged post/comment
    snippet: str | None  # flagged post/comment text


class FlagAction(BaseModel):
    action: Literal["confirm", "dismiss"]


def _flag_outs(db: Db, flags: list[Flag]) -> list[FlagOut]:
    posts = {p.id: p for p in db.scalars(select(Post).where(
        Post.id.in_([f.entity_id for f in flags if f.entity_type == "post"])))}  # fmt: skip
    comments = {c.id: c for c in db.scalars(select(Comment).where(
        Comment.id.in_([f.entity_id for f in flags if f.entity_type == "comment"])))}  # fmt: skip
    owner, snippet = {}, {}
    for f in flags:
        item = posts.get(f.entity_id) or comments.get(f.entity_id)
        owner[f.id] = f.entity_id if f.entity_type == "user" else getattr(item, "author_id", None)
        if item is not None:
            text = (getattr(item, "title", None) or "") + " " + item.body
            snippet[f.id] = text.strip()[:200]
    people = brief_map(db, {u for u in owner.values() if u})
    return [
        FlagOut(id=f.id, entity_type=f.entity_type, entity_id=f.entity_id, model=f.model,
                score=f.score, reasons=f.reasons or [], status=f.status, created_at=f.created_at,
                member=people.get(owner[f.id]), snippet=snippet.get(f.id))
        for f in flags
    ]  # fmt: skip


@router.get("/flags")
def list_flags(
    db: Db, _: AdminUser, status: Literal["open", "confirmed", "dismissed"] = "open",
    limit: int = 100,
) -> list[FlagOut]:  # fmt: skip
    """Highest score first: Isolation Forest scores sit in 0..1, rules in fired/total."""
    flags = db.scalars(
        select(Flag).where(Flag.status == status)
        .order_by(Flag.score.desc(), Flag.model, Flag.id).limit(min(max(limit, 1), 500))
    ).all()  # fmt: skip
    return _flag_outs(db, list(flags))


@router.post("/flags/{flag_id}")
def review_flag(flag_id: uuid.UUID, body: FlagAction, db: Db, admin: AdminUser) -> FlagOut:
    """Confirm hides the content (every post and comment of a flagged member); dismiss keeps
    it. Every open flag on the same entity gets the same decision."""
    flag = db.get(Flag, flag_id)
    if not flag:
        raise ApiError(404, "Flag not found.")
    status = "confirmed" if body.action == "confirm" else "dismissed"
    db.execute(
        update(Flag)
        .where(
            Flag.entity_type == flag.entity_type,
            Flag.entity_id == flag.entity_id,
            (Flag.status == "open") | (Flag.id == flag.id),
        )  # fmt: skip
        .values(status=status, reviewed_by=admin.id, reviewed_at=datetime.now(UTC))
    )
    if status == "confirmed":
        if flag.entity_type == "user":
            db.execute(update(Post).where(Post.author_id == flag.entity_id).values(is_hidden=True))
            db.execute(
                update(Comment).where(Comment.author_id == flag.entity_id).values(is_hidden=True)
            )
        else:
            table = Post if flag.entity_type == "post" else Comment
            db.execute(update(table).where(table.id == flag.entity_id).values(is_hidden=True))
    db.commit()
    db.refresh(flag)
    return _flag_outs(db, [flag])[0]


# ---------- trend alerts ----------


class AlertOut(BaseModel):
    id: uuid.UUID
    topic: TopicBrief
    day: date
    count: float
    baseline_mean: float | None
    z: float | None
    method: str
    status: str


class AlertAction(BaseModel):
    status: Literal["open", "acknowledged", "dismissed"]


def _alert_outs(db: Db, alerts: list[TrendAlert]) -> list[AlertOut]:
    topics = {t.id: t for t in db.scalars(select(Topic).where(
        Topic.id.in_({a.topic_id for a in alerts})))}  # fmt: skip
    return [
        AlertOut(id=a.id, topic=TopicBrief(id=a.topic_id, slug=topics[a.topic_id].slug,
                                           name=topics[a.topic_id].name),
                 day=a.day.astimezone(IST).date(), count=a.count, baseline_mean=a.baseline_mean,
                 z=a.z, method=a.method, status=a.status)
        for a in alerts
    ]  # fmt: skip


@router.get("/alerts")
def list_alerts(
    db: Db, _: AdminUser, method: Literal["zscore", "ewma"] = "zscore",
    status: Literal["open", "acknowledged", "dismissed"] | None = None, limit: int = 100,
) -> list[AlertOut]:  # fmt: skip
    """Newest first. Members per topic-day; z is in standard deviations (EWMA: control-limit
    units, alert at 3)."""
    q = select(TrendAlert).where(TrendAlert.method == method)
    if status:
        q = q.where(TrendAlert.status == status)
    alerts = db.scalars(
        q.order_by(TrendAlert.day.desc(), TrendAlert.z.desc()).limit(min(max(limit, 1), 500))
    ).all()
    return _alert_outs(db, list(alerts))


@router.post("/alerts/{alert_id}")
def review_alert(alert_id: uuid.UUID, body: AlertAction, db: Db, _: AdminUser) -> AlertOut:
    alert = db.get(TrendAlert, alert_id)
    if not alert:
        raise ApiError(404, "Alert not found.")
    alert.status = body.status
    db.commit()
    return _alert_outs(db, [alert])[0]
