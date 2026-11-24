"""Profiles, follows and onboarding (F1)."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from delve.api.common import (
    Page,
    PostOut,
    TopicBrief,
    UserBrief,
    briefs,
    insert_new,
    log_event,
    notify,
    offset,
    page,
    post_outs,
)
from delve.core.deps import CurrentUser, Db
from delve.core.errors import ApiError
from delve.db.models import (
    Collection,
    Comment,
    FollowTopic,
    FollowUser,
    Post,
    Save,
    School,
    Topic,
    User,
    UserTopic,
)
from delve.db.repositories import school_by_slug
from delve.recs import people as people_recs
from delve.search.embed import embed_user

router = APIRouter(tags=["users"])


class ProfileOut(BaseModel):
    user: UserBrief
    school_slug: str | None
    bio: str | None
    interests_text: str | None
    links: list[str]
    topics: list[TopicBrief]
    followers: int
    following: int
    is_following: bool
    is_me: bool


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    bio: str | None = Field(None, max_length=500)
    interests_text: str | None = Field(None, max_length=500)
    links: list[str] | None = Field(None, max_length=5)
    school_slug: str | None = None


class FollowOut(BaseModel):
    following: bool
    followers: int


class ReplyOut(BaseModel):
    id: uuid.UUID
    body: str
    created_at: datetime
    upvote_count: int
    post_id: uuid.UUID
    post_title: str


class CollectionOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_private: bool
    item_count: int
    owner: UserBrief


def user_by_handle(db: Db, handle: str) -> User:
    u = db.scalar(select(User).where(User.handle == handle.lower()))
    if not u:
        raise ApiError(404, "Member not found.")
    return u


def user_topics(db: Db, user_id: uuid.UUID) -> list[TopicBrief]:
    rows = db.execute(
        select(Topic.id, Topic.slug, Topic.name)
        .join(UserTopic, UserTopic.topic_id == Topic.id)
        .where(UserTopic.user_id == user_id)
        .distinct()
        .order_by(Topic.name)
    )
    return [TopicBrief(id=i, slug=s, name=n) for i, s, n in rows]


def profile(db: Db, u: User, me: User) -> ProfileOut:
    followers = db.scalar(select(func.count()).where(FollowUser.followee_id == u.id)) or 0
    following = db.scalar(select(func.count()).where(FollowUser.follower_id == u.id)) or 0
    is_following = db.get(FollowUser, (me.id, u.id)) is not None
    school = db.get(School, u.school_id) if u.school_id else None
    return ProfileOut(
        user=briefs(db, [u])[0],
        school_slug=school.slug if school else None,
        bio=u.bio,
        interests_text=u.interests_text,
        links=list(u.links or []),
        topics=user_topics(db, u.id),
        followers=followers,
        following=following,
        is_following=is_following,
        is_me=u.id == me.id,
    )


def collection_outs(db: Db, cols: list[Collection]) -> list[CollectionOut]:
    if not cols:
        return []
    counts = dict(
        db.execute(
            select(Save.collection_id, func.count())
            .where(Save.collection_id.in_([c.id for c in cols]))
            .group_by(Save.collection_id)
        )
        .tuples()
        .all()
    )
    owners = {b.id: b for b in briefs(db, [db.get(User, uid) for uid in {c.user_id for c in cols}])}
    return [
        CollectionOut(
            id=c.id,
            name=c.name,
            description=c.description,
            is_private=c.is_private,
            item_count=counts.get(c.id, 0),
            owner=owners[c.user_id],
        )
        for c in cols
    ]


@router.get("/users/{handle}")
def get_profile(handle: str, request: Request, db: Db, me: CurrentUser) -> ProfileOut:
    u = user_by_handle(db, handle)
    if u.id != me.id:
        log_event(db, request, me, "view_profile", "user", u.id)
        db.commit()
    return profile(db, u, me)


@router.patch("/users/me")
def update_me(body: ProfileIn, db: Db, me: CurrentUser) -> ProfileOut:
    fields = body.model_dump(exclude_unset=True)
    if "school_slug" in fields:
        slug = fields.pop("school_slug")
        school = school_by_slug(db, slug) if slug else None
        if slug and not school:
            raise ApiError(422, "Unknown school.")
        me.school_id = school.id if school else None
    if "links" in fields:
        links = [x.strip() for x in fields.pop("links") or [] if x.strip()]
        if any(not x.startswith(("https://", "http://")) for x in links):
            raise ApiError(422, "Links must start with http:// or https://.")
        me.links = links
    for k, v in fields.items():
        setattr(me, k, v.strip() if isinstance(v, str) else v)
    if {"bio", "interests_text"} & fields.keys():
        embed_user(db, me)
    db.commit()
    return profile(db, me, me)


@router.get("/users/{handle}/posts")
def user_posts(handle: str, db: Db, me: CurrentUser, cursor: str | None = None) -> Page[PostOut]:
    u, start = user_by_handle(db, handle), offset(cursor)
    posts = db.scalars(
        select(Post)
        .where(Post.author_id == u.id, ~Post.is_hidden)
        .order_by(Post.created_at.desc())
        .offset(start)
        .limit(21)
    ).all()
    return Page[PostOut](**page(post_outs(db, posts, me), start))


@router.get("/users/{handle}/replies")
def user_replies(handle: str, db: Db, me: CurrentUser, cursor: str | None = None) -> Page[ReplyOut]:
    u, start = user_by_handle(db, handle), offset(cursor)
    rows = db.execute(
        select(Comment, func.coalesce(Post.title, func.left(Post.body, 80)))
        .join(Post, Post.id == Comment.post_id)
        .where(Comment.author_id == u.id, ~Comment.is_hidden, ~Post.is_hidden)
        .order_by(Comment.created_at.desc())
        .offset(start)
        .limit(21)
    ).all()
    items = [
        ReplyOut(
            id=c.id,
            body=c.body,
            created_at=c.created_at,
            upvote_count=c.upvote_count,
            post_id=c.post_id,
            post_title=title,
        )
        for c, title in rows
    ]
    return Page[ReplyOut](**page(items, start))


@router.get("/users/{handle}/collections")
def user_collections(handle: str, db: Db, me: CurrentUser) -> list[CollectionOut]:
    u = user_by_handle(db, handle)
    q = select(Collection).where(Collection.user_id == u.id)
    if u.id != me.id:
        q = q.where(~Collection.is_private)  # private collections stay private
    return collection_outs(db, list(db.scalars(q.order_by(Collection.created_at.desc()))))


def _follow_out(db: Db, me: User, u: User) -> FollowOut:
    n = db.scalar(select(func.count()).where(FollowUser.followee_id == u.id)) or 0
    return FollowOut(following=db.get(FollowUser, (me.id, u.id)) is not None, followers=n)


@router.post("/users/{handle}/follow")
def follow_user(handle: str, request: Request, db: Db, me: CurrentUser) -> FollowOut:
    u = user_by_handle(db, handle)
    if u.id == me.id:
        raise ApiError(400, "You can't follow yourself.")
    if insert_new(db, insert(FollowUser).values(follower_id=me.id, followee_id=u.id)):
        log_event(db, request, me, "follow", "user", u.id)
        notify(db, u.id, "follow", me, "user", me.id)
    db.commit()
    return _follow_out(db, me, u)


@router.delete("/users/{handle}/follow")
def unfollow_user(handle: str, db: Db, me: CurrentUser) -> FollowOut:
    u = user_by_handle(db, handle)
    db.execute(
        delete(FollowUser).where(FollowUser.follower_id == me.id, FollowUser.followee_id == u.id)
    )
    db.commit()
    return _follow_out(db, me, u)


# ---------- onboarding ----------


class PersonOut(BaseModel):
    user: UserBrief
    reason: str
    is_following: bool


class Suggestions(BaseModel):
    people: list[PersonOut]
    topics: list[TopicBrief]


class OnboardingIn(BaseModel):
    role: Literal["student", "faculty", "researcher"] | None = None
    school_slug: str | None = None
    topic_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)
    interests_text: str | None = Field(None, max_length=500)
    follow_user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    follow_topic_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)


def suggest_people(db: Db, me: User, topic_ids: list[uuid.UUID], limit: int) -> list[PersonOut]:
    """Members sharing the most of these topics, most-followed first (topic pages)."""
    followed = set(
        db.scalars(select(FollowUser.followee_id).where(FollowUser.follower_id == me.id))
    )
    shared = (
        db.execute(
            select(UserTopic.user_id, func.count(func.distinct(UserTopic.topic_id)).label("n"))
            .join(User, User.id == UserTopic.user_id)
            .where(UserTopic.topic_id.in_(topic_ids), User.id != me.id, User.role != "admin")
            .group_by(UserTopic.user_id)
        ).all()
        if topic_ids
        else []
    )
    popularity = dict(
        db.execute(select(FollowUser.followee_id, func.count()).group_by(FollowUser.followee_id))
        .tuples()
        .all()
    )
    score = {uid: n * 10 for uid, n in shared}
    ranked = sorted(score, key=lambda u: (-score[u], -popularity.get(u, 0), str(u)))[:limit]
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ranked)))}
    shared_n = dict(shared)
    out = []
    for b in briefs(db, [users[u] for u in ranked]):
        n = shared_n.get(b.id, 0)
        reason = (
            f"{n} shared interest{'s' if n > 1 else ''}"
            if n
            else f"Also in {b.school}"
            if b.school
            else "Active in the commons"
        )
        out.append(PersonOut(user=b, reason=reason, is_following=b.id in followed))
    return out


def recommended_people(
    db: Db, me: User, topic_ids: list[uuid.UUID] | None, limit: int
) -> list[PersonOut]:
    """F6 people recommendations with their reasons (`recs/people.py`)."""
    recs = people_recs.recommend(db, me, topic_ids, limit)
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_([i for i, _ in recs])))}
    why = dict(recs)
    return [
        PersonOut(user=b, reason=why[b.id], is_following=False)
        for b in briefs(db, [users[i] for i, _ in recs])
    ]


@router.get("/onboarding/suggestions")
def follow_suggestions(
    db: Db, me: CurrentUser, topic_ids: Annotated[list[uuid.UUID] | None, Query()] = None
) -> Suggestions:
    ids = topic_ids or [t.id for t in user_topics(db, me.id)]
    topics = db.scalars(select(Topic).where(Topic.id.in_(ids)).order_by(Topic.name)).all()
    if not topics and me.school_id:
        topics = db.scalars(
            select(Topic).where(Topic.school_id == me.school_id).order_by(Topic.name)
        ).all()
    return Suggestions(
        people=recommended_people(db, me, topic_ids or None, 12),
        topics=[TopicBrief(id=t.id, slug=t.slug, name=t.name) for t in topics],
    )


@router.post("/onboarding")
def onboarding(body: OnboardingIn, request: Request, db: Db, me: CurrentUser) -> ProfileOut:
    """Role and school are required to finish; interests and follows are skippable.
    What it stores (user_topics source=onboarding, follows) seeds cold-start recommendations."""
    if body.role and me.role != "admin":
        me.role = body.role
    if body.school_slug:
        school = school_by_slug(db, body.school_slug)
        if not school:
            raise ApiError(422, "Unknown school.")
        me.school_id = school.id
    if not me.school_id:
        raise ApiError(422, "Pick a school to continue.")
    if body.interests_text is not None:
        me.interests_text = body.interests_text.strip() or None
    valid = set(db.scalars(select(Topic.id).where(Topic.id.in_(body.topic_ids))))
    for tid in valid:
        db.execute(
            insert(UserTopic)
            .values(user_id=me.id, topic_id=tid, source="onboarding", weight=1.0)
            .on_conflict_do_nothing()
        )
    for tid in set(db.scalars(select(Topic.id).where(Topic.id.in_(body.follow_topic_ids)))):
        db.execute(insert(FollowTopic).values(user_id=me.id, topic_id=tid).on_conflict_do_nothing())
    for uid in set(db.scalars(select(User.id).where(User.id.in_(body.follow_user_ids)))) - {me.id}:
        if insert_new(db, insert(FollowUser).values(follower_id=me.id, followee_id=uid)):
            log_event(db, request, me, "follow", "user", uid, {"via": "onboarding"})
            notify(db, uid, "follow", me, "user", me.id)
    me.onboarded_at = me.onboarded_at or datetime.now(UTC)
    db.flush()
    embed_user(db, me)
    db.commit()
    return profile(db, me, me)
