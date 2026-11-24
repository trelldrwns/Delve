"""Posts, threads, votes, Home feed and Commons (F2)."""

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, extract, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from delve.api.common import (
    Page,
    PostOut,
    UserBrief,
    brief_map,
    insert_new,
    log_event,
    notify,
    offset,
    page,
    post_outs,
    visible_post,
    voted_ids,
)
from delve.core.deps import CurrentUser, Db
from delve.core.errors import ApiError
from delve.db.models import (
    Comment,
    FollowTopic,
    FollowUser,
    Paper,
    Post,
    PostAttachment,
    PostTopic,
    RecsCache,
    School,
    Topic,
    User,
    UserTopic,
    Vote,
)
from delve.search.embed import post_text
from delve.spam import check as spam_check
from delve.text import embeddings

router = APIRouter(tags=["posts"])


class PostIn(BaseModel):
    type: Literal["discussion", "question", "paper_share"]
    title: str | None = Field(None, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    topic_ids: list[uuid.UUID] = Field(min_length=1, max_length=5)
    paper_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    parent_id: uuid.UUID | None = None


class CommentOut(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    parent_id: uuid.UUID | None
    author: UserBrief
    body: str
    created_at: datetime
    upvote_count: int
    voted: bool


class PostDetail(BaseModel):
    post: PostOut
    comments: list[CommentOut]
    can_resolve: bool
    can_delete: bool


class ResolveIn(BaseModel):
    comment_id: uuid.UUID | None


class VoteOut(BaseModel):
    voted: bool
    count: int


def comment_outs(db: Db, comments: list[Comment], me: User) -> list[CommentOut]:
    authors = brief_map(db, {c.author_id for c in comments})
    voted = voted_ids(db, me, "comment", [c.id for c in comments])
    return [
        CommentOut(
            id=c.id,
            post_id=c.post_id,
            parent_id=c.parent_id,
            author=authors[c.author_id],
            body=c.body,
            created_at=c.created_at,
            upvote_count=c.upvote_count,
            voted=c.id in voted,
        )
        for c in comments
    ]


def refresh_comment_count(db: Db, post: Post) -> None:
    post.comment_count = (
        db.scalar(select(func.count()).where(Comment.post_id == post.id, ~Comment.is_hidden)) or 0
    )


# ---------- create / read / delete ----------


@router.post("/posts", status_code=201)
def create_post(body: PostIn, request: Request, db: Db, me: CurrentUser) -> PostOut:
    if body.type == "question" and not (body.title or "").strip():
        raise ApiError(422, "Questions need a title.")
    if body.type == "paper_share" and not body.paper_ids:
        raise ApiError(422, "Attach the paper you're sharing.")
    topics = set(db.scalars(select(Topic.id).where(Topic.id.in_(body.topic_ids))))
    if not topics:
        raise ApiError(422, "Pick at least one topic.")
    papers = list(dict.fromkeys(body.paper_ids))
    if len(set(db.scalars(select(Paper.id).where(Paper.id.in_(papers))))) != len(papers):
        raise ApiError(422, "One of the attached papers no longer exists.")
    spam_check.rate(me.id)
    post = Post(
        author_id=me.id,
        type=body.type,
        title=(body.title or "").strip() or None,
        body=body.body.strip(),
    )
    post.embedding = embeddings.embed([post_text(post)])[0]
    db.add(post)
    db.flush()
    db.add_all(PostTopic(post_id=post.id, topic_id=t) for t in topics)
    db.add_all(PostAttachment(post_id=post.id, paper_id=p) for p in papers)
    spam_check.duplicate(db, post)
    log_event(db, request, me, "post_create", "post", post.id, {"type": body.type})
    db.commit()
    return post_outs(db, [post], me)[0]


@router.get("/posts/{post_id}")
def get_post(post_id: uuid.UUID, request: Request, db: Db, me: CurrentUser) -> PostDetail:
    post = visible_post(db, post_id)
    comments = db.scalars(
        select(Comment)
        .where(Comment.post_id == post.id, ~Comment.is_hidden)
        .order_by(Comment.created_at, Comment.id)
    ).all()
    log_event(db, request, me, "view_post", "post", post.id)
    db.commit()
    mine_or_admin = post.author_id == me.id or me.role == "admin"
    return PostDetail(
        post=post_outs(db, [post], me)[0],
        comments=comment_outs(db, list(comments), me),
        can_resolve=post.type == "question" and mine_or_admin,
        can_delete=mine_or_admin,
    )


def _clear_votes(db: Db, target: str, ids: list[uuid.UUID]) -> None:
    if ids:
        db.execute(delete(Vote).where(Vote.target_type == target, Vote.target_id.in_(ids)))


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: uuid.UUID, db: Db, me: CurrentUser) -> None:
    post = visible_post(db, post_id)
    if post.author_id != me.id and me.role != "admin":
        raise ApiError(403, "Only the author can delete this post.")
    _clear_votes(
        db, "comment", list(db.scalars(select(Comment.id).where(Comment.post_id == post.id)))
    )
    _clear_votes(db, "post", [post.id])
    post.resolved_comment_id = None
    db.flush()
    db.delete(post)  # comments, topics and attachments cascade
    db.commit()


@router.post("/posts/{post_id}/resolve")
def resolve(post_id: uuid.UUID, body: ResolveIn, db: Db, me: CurrentUser) -> PostOut:
    """The asker or an admin marks one reply as the answer (or clears it with null)."""
    post = visible_post(db, post_id)
    if post.type != "question":
        raise ApiError(400, "Only questions can be resolved.")
    if post.author_id != me.id and me.role != "admin":
        raise ApiError(403, "Only the asker can pick the answer.")
    if body.comment_id:
        c = db.get(Comment, body.comment_id)
        if not c or c.post_id != post.id or c.is_hidden:
            raise ApiError(404, "Reply not found.")
        if post.resolved_comment_id != c.id:
            notify(db, c.author_id, "answer", me, "post", post.id)
    post.resolved_comment_id = body.comment_id
    post.is_resolved = body.comment_id is not None
    db.commit()
    return post_outs(db, [post], me)[0]


@router.post("/posts/{post_id}/comments", status_code=201)
def create_comment(
    post_id: uuid.UUID, body: CommentIn, request: Request, db: Db, me: CurrentUser
) -> CommentOut:
    post = visible_post(db, post_id)
    parent = None
    if body.parent_id:
        parent = db.get(Comment, body.parent_id)
        if not parent or parent.post_id != post.id or parent.is_hidden:
            raise ApiError(404, "The reply you answered was removed.")
    c = Comment(post_id=post.id, parent_id=body.parent_id, author_id=me.id, body=body.body.strip())
    db.add(c)
    db.flush()
    refresh_comment_count(db, post)
    log_event(db, request, me, "comment_create", "comment", c.id, {"post_id": str(post.id)})
    notify(db, post.author_id, "reply", me, "post", post.id)
    if parent and parent.author_id != post.author_id:
        notify(db, parent.author_id, "reply_comment", me, "post", post.id)
    db.commit()
    return comment_outs(db, [c], me)[0]


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: uuid.UUID, db: Db, me: CurrentUser) -> None:
    c = db.get(Comment, comment_id)
    if not c:
        raise ApiError(404, "Reply not found.")
    if c.author_id != me.id and me.role != "admin":
        raise ApiError(403, "Only the author can delete this reply.")
    post = db.get(Post, c.post_id)
    # the reply and every reply under it go (parent_id cascades); collect them for their votes
    tree, frontier = [c.id], [c.id]
    while frontier:
        frontier = list(db.scalars(select(Comment.id).where(Comment.parent_id.in_(frontier))))
        tree += frontier
    _clear_votes(db, "comment", tree)
    if post.resolved_comment_id in tree:
        post.resolved_comment_id, post.is_resolved = None, False
    db.flush()
    db.delete(c)
    db.flush()
    refresh_comment_count(db, post)
    db.commit()


# ---------- votes ----------


def _target(db: Db, target: str, target_id: uuid.UUID) -> Post | Comment:
    obj = db.get(Post if target == "post" else Comment, target_id)
    if not obj or obj.is_hidden:
        raise ApiError(404, "Not found.")
    return obj


def _recount(db: Db, obj: Post | Comment, target: str) -> int:
    obj.upvote_count = (
        db.scalar(select(func.count()).where(Vote.target_type == target, Vote.target_id == obj.id))
        or 0
    )
    return obj.upvote_count


@router.put("/votes/{target}/{target_id}")
def upvote(
    target: Literal["post", "comment"],
    target_id: uuid.UUID,
    request: Request,
    db: Db,
    me: CurrentUser,
) -> VoteOut:
    obj = _target(db, target, target_id)
    if insert_new(
        db, insert(Vote).values(user_id=me.id, target_type=target, target_id=obj.id, value=1)
    ):
        log_event(db, request, me, "upvote", target, obj.id)
        post_id = obj.id if isinstance(obj, Post) else obj.post_id
        notify(db, obj.author_id, f"upvote_{target}", me, "post", post_id)
    n = _recount(db, obj, target)
    db.commit()
    return VoteOut(voted=True, count=n)


@router.delete("/votes/{target}/{target_id}")
def remove_vote(
    target: Literal["post", "comment"], target_id: uuid.UUID, db: Db, me: CurrentUser
) -> VoteOut:
    obj = _target(db, target, target_id)
    db.execute(
        delete(Vote).where(
            Vote.user_id == me.id, Vote.target_type == target, Vote.target_id == obj.id
        )
    )
    n = _recount(db, obj, target)
    db.commit()
    return VoteOut(voted=False, count=n)


# ---------- Commons ----------


def age_hours():
    return extract("epoch", func.now() - Post.created_at) / 3600.0


def hot_score():
    """(upvotes + comments * 0.5) / (age_hours + 2)^1.5 (MAIN_PROMPT F2)."""
    return (Post.upvote_count + Post.comment_count * 0.5) / func.power(age_hours() + 2, 1.5)


TOP_WINDOWS = {"7d": 7, "30d": 30, "all": None}


@router.get("/commons")
def commons(
    db: Db,
    me: CurrentUser,
    sort: Literal["hot", "new", "top", "unanswered"] = "hot",
    window: Literal["7d", "30d", "all"] = "7d",
    school: str | None = None,
    topic: str | None = None,
    type: Literal["discussion", "question", "paper_share"] | None = None,
    cursor: str | None = None,
) -> Page[PostOut]:
    start = offset(cursor)
    q = select(Post).where(~Post.is_hidden)
    if school:
        q = q.join(User, User.id == Post.author_id).join(School, School.id == User.school_id)
        q = q.where(School.slug == school)
    if topic:
        q = q.where(
            Post.id.in_(
                select(PostTopic.post_id)
                .join(Topic, Topic.id == PostTopic.topic_id)
                .where(Topic.slug == topic)
            )
        )
    if type:
        q = q.where(Post.type == type)
    if sort == "hot":
        q = q.order_by(hot_score().desc(), Post.created_at.desc())
    elif sort == "new":
        q = q.order_by(Post.created_at.desc())
    elif sort == "top":
        if days := TOP_WINDOWS[window]:
            q = q.where(Post.created_at >= func.now() - timedelta(days=days))
        q = q.order_by(Post.upvote_count.desc(), Post.comment_count.desc(), Post.created_at.desc())
    else:
        q = q.where(Post.type == "question", ~Post.is_resolved).order_by(Post.created_at.desc())
    posts = db.scalars(q.order_by(Post.id).offset(start).limit(21)).all()
    return Page[PostOut](**page(post_outs(db, posts, me), start))


# ---------- Home feed ----------

FEED_WINDOW_DAYS = 60
FEED_CANDIDATES = 400
HALF_LIFE_H = 72.0


def diversify(posts: list[Post], max_run: int = 2) -> list[Post]:
    """Reorder so no author appears more than `max_run` times in a row, keeping rank otherwise."""
    out: list[Post] = []
    rest = list(posts)
    while rest:
        run_author = (
            out[-1].author_id
            if len(out) >= max_run and len({p.author_id for p in out[-max_run:]}) == 1
            else None
        )
        i = next((k for k, p in enumerate(rest) if p.author_id != run_author), 0)
        out.append(rest.pop(i))
    return out


def rec_post_ids(db: Db, me: User) -> set[uuid.UUID]:
    """Post recommendations from F6 (filled by the nightly recs job; empty before phase 6)."""
    row = db.get(RecsCache, (me.id, "posts"))
    ids = set()
    for item in row.items if row else []:
        raw = item.get("id") if isinstance(item, dict) else item
        try:
            ids.add(uuid.UUID(str(raw)))
        except ValueError:
            continue
    return ids


def for_you(db: Db, me: User) -> list[Post]:
    """Candidates from followed people, followed or declared topics and F6 recs, ranked by
    recency_decay x (engagement + affinity), deduped, max 2 consecutive posts per author."""
    people = set(db.scalars(select(FollowUser.followee_id).where(FollowUser.follower_id == me.id)))
    followed_topics = set(
        db.scalars(select(FollowTopic.topic_id).where(FollowTopic.user_id == me.id))
    )
    interest_topics = set(db.scalars(select(UserTopic.topic_id).where(UserTopic.user_id == me.id)))
    topics = followed_topics | interest_topics
    recs = rec_post_ids(db, me)
    if not (people or topics or recs):
        return []
    since = datetime.now(UTC) - timedelta(days=FEED_WINDOW_DAYS)
    in_topics = select(PostTopic.post_id).where(PostTopic.topic_id.in_(topics))
    posts = db.scalars(
        select(Post)
        .where(
            ~Post.is_hidden,
            Post.author_id != me.id,
            or_(Post.author_id.in_(people), Post.id.in_(in_topics), Post.id.in_(recs)),
            or_(Post.created_at >= since, Post.id.in_(recs)),
        )
        .order_by(Post.created_at.desc())
        .limit(FEED_CANDIDATES)
    ).all()
    post_topics: dict[uuid.UUID, set[uuid.UUID]] = {}
    for pid, tid in db.execute(
        select(PostTopic.post_id, PostTopic.topic_id).where(
            PostTopic.post_id.in_([p.id for p in posts])
        )
    ):
        post_topics.setdefault(pid, set()).add(tid)
    now = datetime.now(UTC)

    def score(p: Post) -> float:
        age_h = max(0.0, (now - p.created_at).total_seconds() / 3600)
        decay = 0.5 ** (age_h / HALF_LIFE_H)
        engagement = math.log1p(p.upvote_count + 0.5 * p.comment_count)
        mine = post_topics.get(p.id, set())
        affinity = (
            (1.5 if p.author_id in people else 0)
            + 0.75 * len(mine & followed_topics)
            + 0.5 * len(mine & interest_topics)
            + (1.0 if p.id in recs else 0)
        )
        return decay * (engagement + affinity)

    ranked = sorted(posts, key=lambda p: (-score(p), str(p.id)))
    return diversify(ranked)


@router.get("/feed")
def feed(
    db: Db,
    me: CurrentUser,
    tab: Literal["foryou", "following"] = "foryou",
    cursor: str | None = None,
) -> Page[PostOut]:
    start = offset(cursor)
    if tab == "following":
        posts = db.scalars(
            select(Post)
            .where(
                ~Post.is_hidden,
                Post.author_id.in_(
                    select(FollowUser.followee_id).where(FollowUser.follower_id == me.id)
                ),
            )
            .order_by(Post.created_at.desc(), Post.id)
            .offset(start)
            .limit(21)
        ).all()
    else:
        # shortcut: the For you list is recomputed per page (400 candidates, cheap at this
        # scale); cache it per user in recs_cache if the feed gets slow
        posts = for_you(db, me)[start : start + 21]
    return Page[PostOut](**page(post_outs(db, posts, me), start))
