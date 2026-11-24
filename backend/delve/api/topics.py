"""Topics: list, page, follow, related papers and people, tag suggestions (F1, F2)."""

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from delve.api.common import PaperCard, TopicBrief, paper_cards
from delve.api.users import PersonOut, suggest_people
from delve.core.deps import CurrentUser, Db
from delve.core.errors import ApiError
from delve.db.models import FollowTopic, Paper, PaperTopic, School, Topic
from delve.text import embeddings
from delve.trends import job as trends_job

router = APIRouter(prefix="/topics", tags=["topics"])


class TopicOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    school: str | None
    school_slug: str | None
    followed: bool
    followers: int
    trending: bool
    trend_score: float | None  # decayed 7-day activity / 28-day baseline, when trending


class FollowTopicOut(BaseModel):
    followed: bool
    followers: int


class SuggestIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


def topic_by_slug(db: Db, slug: str) -> Topic:
    t = db.scalar(select(Topic).where(Topic.slug == slug))
    if not t:
        raise ApiError(404, "Topic not found.")
    return t


def topic_outs(db: Db, topics: list[Topic], me: CurrentUser) -> list[TopicOut]:
    schools = {s.id: s for s in db.scalars(select(School))}
    followers = dict(
        db.execute(select(FollowTopic.topic_id, func.count()).group_by(FollowTopic.topic_id))
        .tuples()
        .all()
    )
    mine = set(db.scalars(select(FollowTopic.topic_id).where(FollowTopic.user_id == me.id)))
    hot = trends_job.current_trending(db)
    return [
        TopicOut(
            id=t.id,
            slug=t.slug,
            name=t.name,
            school=schools[t.school_id].name if t.school_id else None,
            school_slug=schools[t.school_id].slug if t.school_id else None,
            followed=t.id in mine,
            followers=followers.get(t.id, 0),
            trending=t.id in hot,
            trend_score=hot.get(t.id),
        )
        for t in topics
    ]


@router.get("/trending")
def trending_topics(db: Db, me: CurrentUser) -> list[TopicOut]:
    """Trending now, highest score first (F7)."""
    hot = trends_job.current_trending(db)
    topics = list(db.scalars(select(Topic).where(Topic.id.in_(hot))))
    return sorted(topic_outs(db, topics, me), key=lambda t: -(t.trend_score or 0))


@router.get("")
def list_topics(db: Db, me: CurrentUser) -> list[TopicOut]:
    return topic_outs(db, list(db.scalars(select(Topic).order_by(Topic.name))), me)


@router.post("/suggest")
def suggest_topics(body: SuggestIn, db: Db, _: CurrentUser) -> list[TopicBrief]:
    """Tags for a draft post: the 5 topics whose name embedding is closest to the text."""
    vec = embeddings.embed([body.text])[0]
    rows = db.scalars(
        select(Topic)
        .where(Topic.embedding.isnot(None))
        .order_by(Topic.embedding.cosine_distance(vec))
        .limit(5)
    )
    return [TopicBrief(id=t.id, slug=t.slug, name=t.name) for t in rows]


@router.get("/{slug}")
def get_topic(slug: str, db: Db, me: CurrentUser) -> TopicOut:
    return topic_outs(db, [topic_by_slug(db, slug)], me)[0]


def _follow_out(db: Db, me: CurrentUser, t: Topic) -> FollowTopicOut:
    n = db.scalar(select(func.count()).where(FollowTopic.topic_id == t.id)) or 0
    return FollowTopicOut(followed=db.get(FollowTopic, (me.id, t.id)) is not None, followers=n)


@router.post("/{slug}/follow")
def follow_topic(slug: str, db: Db, me: CurrentUser) -> FollowTopicOut:
    t = topic_by_slug(db, slug)
    db.execute(insert(FollowTopic).values(user_id=me.id, topic_id=t.id).on_conflict_do_nothing())
    db.commit()
    return _follow_out(db, me, t)


@router.delete("/{slug}/follow")
def unfollow_topic(slug: str, db: Db, me: CurrentUser) -> FollowTopicOut:
    t = topic_by_slug(db, slug)
    db.execute(
        delete(FollowTopic).where(FollowTopic.user_id == me.id, FollowTopic.topic_id == t.id)
    )
    db.commit()
    return _follow_out(db, me, t)


@router.get("/{slug}/papers")
def topic_papers(slug: str, db: Db, me: CurrentUser) -> list[PaperCard]:
    """Most relevant papers for the topic: topic score, nudged by saves and citations."""
    t = topic_by_slug(db, slug)
    rank = PaperTopic.score + 0.02 * func.ln(1 + Paper.cited_by_count) + 0.05 * Paper.save_count
    papers = db.scalars(
        select(Paper)
        .join(PaperTopic, PaperTopic.paper_id == Paper.id)
        .where(PaperTopic.topic_id == t.id, Paper.canonical)
        .order_by(rank.desc(), Paper.id)
        .limit(20)
    ).all()
    return paper_cards(db, papers, me)


@router.get("/{slug}/people")
def topic_people(slug: str, db: Db, me: CurrentUser) -> list[PersonOut]:
    t = topic_by_slug(db, slug)
    return suggest_people(db, me, [t.id], 20)
