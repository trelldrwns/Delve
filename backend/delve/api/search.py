"""Unified search (F5): four panels, each BM25 + dense fused with RRF (MAIN_PROMPT §8.1)."""

import time
import uuid
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from delve.api.common import PaperCard, PostOut, briefs, log_event, paper_cards, post_outs
from delve.api.users import PersonOut
from delve.core.deps import CurrentUser, Db
from delve.core.errors import ApiError
from delve.db.models import (
    FollowUser,
    MemberAuthorLink,
    Paper,
    PaperAuthor,
    Post,
    Save,
    Topic,
    User,
    UserTopic,
)
from delve.ingest.resolver import find_existing, parse_identifier
from delve.search import service
from delve.search.fusion import Hit

router = APIRouter(tags=["search"])
Panel = Literal["all", "papers", "library", "people", "posts"]
PREVIEW, FULL = 4, 20


class Explain(BaseModel):
    """Why this result: each retriever's rank, the fused score and the boosts."""

    bm25_rank: int | None
    dense_rank: int | None
    rrf: float
    boost: float  # PageRank percentile (papers, people)
    prior: float  # save-count prior (Library)
    final: float
    exact: bool = False  # DOI / arXiv ID match


class PaperHit(BaseModel):
    paper: PaperCard
    explain: Explain


class PersonHit(BaseModel):
    person: PersonOut
    explain: Explain


class PostHit(BaseModel):
    post: PostOut
    explain: Explain


class SearchOut(BaseModel):
    query: str
    papers: list[PaperHit] = []
    library: list[PaperHit] = []
    people: list[PersonHit] = []
    posts: list[PostHit] = []
    took_ms: int


class ClickIn(BaseModel):
    q: str = Field(max_length=300)
    panel: Literal["papers", "library", "people", "posts"]
    entity_id: uuid.UUID
    rank: int = Field(ge=1, le=100)


EXACT = Explain(bm25_rank=None, dense_rank=None, rrf=0, boost=0, prior=0, final=1, exact=True)


@router.get("/search")
def search(
    request: Request,
    db: Db,
    me: CurrentUser,
    q: str = Query(min_length=1, max_length=300),
    panel: Panel = "all",
    limit: int | None = Query(None, ge=1, le=50),
) -> SearchOut:
    t0 = time.perf_counter()
    q = q.strip()
    if not q:
        raise ApiError(422, "Type something to search for.")
    n = limit or (PREVIEW if panel == "all" else FULL)
    out = SearchOut(query=q, took_ms=0)

    kind, value = parse_identifier(q)
    if kind in ("doi", "arxiv"):  # an identifier is an exact lookup, not a text query
        p = find_existing(db, kind, value)
        if p is not None:
            card = paper_cards(db, [p], me)[0]
            out.papers = [PaperHit(paper=card, explain=EXACT)]
            out.library = out.papers if p.save_count else []
    else:
        _panels(db, me, q, panel, n, out)

    log_event(db, request, me, "search", meta={"panel": panel}, query=q)
    db.commit()
    out.took_ms = int((time.perf_counter() - t0) * 1000)
    return out


def _panels(db: Db, me: User, q: str, panel: str, n: int, out: SearchOut) -> None:
    want = {panel} if panel != "all" else {"papers", "library", "people", "posts"}
    qvec = service.embed_query(q)
    paper_hits: list[Hit] = []
    if want & {"papers", "people"}:  # people are boosted by authorship of the top papers
        paper_hits = service.search_papers(db, q, qvec)
        if "papers" in want:
            out.papers = _paper_hits(db, me, paper_hits[:n])
    if "library" in want:
        lib = service.search_papers(db, q, qvec, library=True)
        mine = _saved_by(db, me, [h.id for h in lib])
        lib.sort(key=lambda h: h.id not in mine)  # stable: the viewer's own saves first
        out.library = _paper_hits(db, me, lib[:n])
    if "people" in want:
        author_of = _authors_of(db, [h.id for h in paper_hits[:10]])
        hits = service.search_people(db, q, qvec, {u: p for u, (p, _) in author_of.items()})
        out.people = _person_hits(db, me, q, hits[:n], author_of)
    if "posts" in want:
        hits = service.search_posts(db, q, qvec)[:n]
        posts = {p.id: p for p in db.scalars(select(Post).where(Post.id.in_([h.id for h in hits])))}
        rows = post_outs(db, [posts[h.id] for h in hits if h.id in posts], me)
        by_id = {r.id: r for r in rows}
        out.posts = [
            PostHit(post=by_id[h.id], explain=Explain(**h.explain())) for h in hits if h.id in by_id
        ]


def _saved_by(db: Db, me: User, ids: list) -> set:
    return set(
        db.scalars(select(Save.paper_id).where(Save.user_id == me.id, Save.paper_id.in_(ids)))
    )


def _paper_hits(db: Db, me: User, hits: list[Hit]) -> list[PaperHit]:
    papers = {p.id: p for p in db.scalars(select(Paper).where(Paper.id.in_([h.id for h in hits])))}
    ordered = [h for h in hits if h.id in papers]
    cards = paper_cards(db, [papers[h.id] for h in ordered], me)
    return [
        PaperHit(paper=c, explain=Explain(**h.explain()))
        for c, h in zip(cards, ordered, strict=True)
    ]


def _authors_of(db: Db, paper_ids: list) -> dict[uuid.UUID, tuple[uuid.UUID, str]]:
    """Members linked to an author of one of these papers -> (first such paper, its title)."""
    if not paper_ids:
        return {}
    rank = {p: i for i, p in enumerate(paper_ids)}
    rows = db.execute(
        select(MemberAuthorLink.user_id, Paper.id, Paper.title)
        .join(PaperAuthor, PaperAuthor.author_id == MemberAuthorLink.author_id)
        .join(Paper, Paper.id == PaperAuthor.paper_id)
        .where(Paper.id.in_(paper_ids))
    ).all()
    out: dict = {}
    for uid, pid, title in sorted(rows, key=lambda r: rank[r[1]]):
        out.setdefault(uid, (pid, title))
    return out


def _person_hits(db: Db, me: User, q: str, hits: list[Hit], author_of: dict) -> list[PersonHit]:
    ids = [h.id for h in hits]
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))}
    ordered = [h for h in hits if h.id in users]
    followed = set(
        db.scalars(
            select(FollowUser.followee_id).where(
                FollowUser.follower_id == me.id, FollowUser.followee_id.in_(ids)
            )
        )
    )
    topics: dict = {}
    for uid, name in db.execute(
        select(UserTopic.user_id, Topic.name)
        .join(Topic, Topic.id == UserTopic.topic_id)
        .where(UserTopic.user_id.in_(ids))
        .order_by(UserTopic.weight.desc(), Topic.name)
    ):
        topics.setdefault(uid, []).append(name)
    words = set(q.lower().split())
    out = []
    for b, h in zip(briefs(db, [users[h.id] for h in ordered]), ordered, strict=True):
        names = list(dict.fromkeys(topics.get(b.id, [])))
        if b.id in author_of:
            reason = f"Author of “{author_of[b.id][1]}”"
        elif match := next((t for t in names if words & set(t.lower().split())), None):
            reason = f"Works on {match}"
        elif names:
            reason = f"Interested in {names[0]}"
        else:
            reason = b.school or "Member"
        out.append(
            PersonHit(
                person=PersonOut(user=b, reason=reason, is_following=b.id in followed),
                explain=Explain(**h.explain()),
            )
        )
    return out


@router.post("/search/click", status_code=204)
def search_click(body: ClickIn, request: Request, db: Db, me: CurrentUser) -> None:
    entity = {"papers": "paper", "library": "paper", "people": "user", "posts": "post"}
    log_event(
        db,
        request,
        me,
        "search_click",
        entity[body.panel],
        body.entity_id,
        {"rank": body.rank, "panel": body.panel},
        query=body.q.strip(),
    )
    db.commit()
