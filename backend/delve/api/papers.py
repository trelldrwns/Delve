"""Paper detail (F3): sources, authors linked to members, citations, discussions, members."""

import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from delve.api.common import (
    PaperCard,
    PostOut,
    TopicBrief,
    UserBrief,
    brief_map,
    canonical_paper,
    log_event,
    paper_cards,
    post_outs,
)
from delve.api.users import PersonOut
from delve.core.deps import CurrentUser, Db
from delve.db.models import (
    Citation,
    MemberAuthorLink,
    Paper,
    PaperAlsoSaved,
    PaperAuthor,
    PaperSource,
    PaperTopic,
    Post,
    PostAttachment,
    PostTopic,
    Save,
    Topic,
    User,
    UserTopic,
)

router = APIRouter(prefix="/papers", tags=["papers"])


class SourceOut(BaseModel):
    source: str
    source_id: str


class AuthorOut(BaseModel):
    name: str
    member: UserBrief | None


class MySave(BaseModel):
    save_id: uuid.UUID
    note: str | None
    collection_ids: list[uuid.UUID]


class PaperDetail(BaseModel):
    card: PaperCard
    abstract: str | None
    doi: str | None
    arxiv_id: str | None
    pdf_url: str | None
    cited_by_count: int
    sources: list[SourceOut]
    authors: list[AuthorOut]
    topics: list[TopicBrief]
    my_save: MySave | None
    cites: list[PaperCard]
    cites_count: int
    cited_by: list[PaperCard]
    cited_by_in_corpus: int
    also_saved: list[PaperCard]
    related_posts: list[PostOut]
    members: list[PersonOut]


def _authors(db: Db, paper_id: uuid.UUID) -> list[AuthorOut]:
    rows = db.execute(
        select(PaperAuthor.raw_name, PaperAuthor.author_id)
        .where(PaperAuthor.paper_id == paper_id)
        .order_by(PaperAuthor.position)
    ).all()
    links = dict(
        db.execute(
            select(MemberAuthorLink.author_id, MemberAuthorLink.user_id).where(
                MemberAuthorLink.author_id.in_([a for _, a in rows])
            )
        )
        .tuples()
        .all()
    )
    members = brief_map(db, set(links.values()))
    return [
        AuthorOut(name=n, member=members.get(links[a]) if a in links else None) for n, a in rows
    ]


def _cards_where(db: Db, me: User, ids, limit: int = 10) -> list[PaperCard]:
    papers = db.scalars(
        select(Paper)
        .where(Paper.id.in_(ids), Paper.canonical)
        .order_by(Paper.cited_by_count.desc(), Paper.id)
        .limit(limit)
    ).all()
    return paper_cards(db, papers, me)


def _members(db: Db, me: User, paper_id: uuid.UUID, topic_ids: list[uuid.UUID]) -> list[PersonOut]:
    """Members who wrote it first, then members whose interests cover its topics."""
    authors = list(
        db.scalars(
            select(MemberAuthorLink.user_id)
            .join(PaperAuthor, PaperAuthor.author_id == MemberAuthorLink.author_id)
            .where(PaperAuthor.paper_id == paper_id)
        )
    )
    by_topic = list(
        db.scalars(
            select(UserTopic.user_id)
            .join(User, User.id == UserTopic.user_id)
            .where(UserTopic.topic_id.in_(topic_ids), User.role != "admin", User.id != me.id)
            .group_by(UserTopic.user_id)
            .order_by(func.sum(UserTopic.weight).desc(), UserTopic.user_id)
            .limit(6)
        )
    )
    ids = list(dict.fromkeys(authors + by_topic))[:6]
    people = brief_map(db, set(ids))
    return [
        PersonOut(
            user=people[i],
            reason="Author of this paper" if i in authors else "Works on this topic",
            is_following=False,
        )
        for i in ids
        if i in people
    ]


@router.get("/{paper_id}")
def get_paper(paper_id: uuid.UUID, request: Request, db: Db, me: CurrentUser) -> PaperDetail:
    p = canonical_paper(db, paper_id)
    log_event(db, request, me, "view_paper", "paper", p.id)
    db.commit()

    sources = db.execute(
        select(PaperSource.source, PaperSource.source_id)
        .where(PaperSource.paper_id == p.id)
        .order_by(PaperSource.source)
    ).all()
    topics = db.execute(
        select(Topic.id, Topic.slug, Topic.name)
        .join(PaperTopic, PaperTopic.topic_id == Topic.id)
        .where(PaperTopic.paper_id == p.id)
        .order_by(PaperTopic.score.desc())
    ).all()
    topic_ids = [t[0] for t in topics]

    saves = db.scalars(
        select(Save)
        .where(Save.user_id == me.id, Save.paper_id == p.id)
        .order_by(Save.collection_id.is_(None).desc(), Save.created_at)
    ).all()
    my_save = (
        MySave(
            save_id=saves[0].id,
            note=saves[0].note,
            collection_ids=[s.collection_id for s in saves if s.collection_id],
        )
        if saves
        else None
    )

    cites_q = select(Citation.cited_id).where(Citation.citing_id == p.id)
    cited_q = select(Citation.citing_id).where(Citation.cited_id == p.id)

    also = db.get(PaperAlsoSaved, p.id)  # filled by the phase 6 recs job
    also_ids = [
        uuid.UUID(str(i["id"] if isinstance(i, dict) else i)) for i in (also.items if also else [])
    ]
    also_papers = {x.id: x for x in db.scalars(select(Paper).where(Paper.id.in_(also_ids)))}

    attached = select(PostAttachment.post_id).where(PostAttachment.paper_id == p.id)
    in_topics = select(PostTopic.post_id).where(PostTopic.topic_id.in_(topic_ids[:1]))
    posts = list(
        db.scalars(
            select(Post)
            .where(~Post.is_hidden, Post.id.in_(attached))
            .order_by(Post.created_at.desc())
            .limit(5)
        )
    )
    if len(posts) < 5:
        posts += db.scalars(
            select(Post)
            .where(~Post.is_hidden, Post.id.in_(in_topics), Post.id.notin_([x.id for x in posts]))
            .order_by((Post.upvote_count + Post.comment_count).desc(), Post.id)
            .limit(5 - len(posts))
        ).all()

    return PaperDetail(
        card=paper_cards(db, [p], me)[0],
        abstract=p.abstract,
        doi=p.doi,
        arxiv_id=p.arxiv_id,
        pdf_url=p.pdf_url,
        cited_by_count=p.cited_by_count,
        sources=[SourceOut(source=s, source_id=i) for s, i in sources],
        authors=_authors(db, p.id),
        topics=[TopicBrief(id=i, slug=s, name=n) for i, s, n in topics],
        my_save=my_save,
        cites=_cards_where(db, me, cites_q),
        cites_count=db.scalar(select(func.count()).select_from(cites_q.subquery())) or 0,
        cited_by=_cards_where(db, me, cited_q),
        cited_by_in_corpus=db.scalar(select(func.count()).select_from(cited_q.subquery())) or 0,
        also_saved=paper_cards(db, [also_papers[i] for i in also_ids if i in also_papers], me),
        related_posts=post_outs(db, posts, me),
        members=_members(db, me, p.id, topic_ids),
    )
