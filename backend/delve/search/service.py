"""Per-panel retrieval for `/api/search` (MAIN_PROMPT §8.1).

Each panel runs BM25 (in-process `bm25s` index) and dense retrieval (pgvector cosine over the
panel's embedding column), fuses the two ranked lists with RRF, then adds a PageRank boost
(papers, people) or a save-count prior (Library).

BM25 indexes live in the API process and rebuild when the panel's rows change: each index keeps
a signature (row counts + newest `updated_at`) that is re-read at most every CHECK_SECONDS.
"""

import math
import threading
import time
import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from delve.db.models import Paper, Post, User
from delve.search.bm25 import Bm25Index
from delve.search.fusion import Hit, fuse
from delve.text import embeddings

K = 50  # candidates per retriever
DENSE_MIN_SIM = 0.2  # below this cosine a dense "match" is noise (MiniLM unrelated pairs ~0.0-0.15)
CHECK_SECONDS = 15.0
# Weights chosen on the 20 dev queries by `python -m delve.eval search` (eval/results/search.json)
DENSE_WEIGHT = 8.0  # dense list weight in RRF (BM25 = 1): dense ranks first, BM25 adds recall
LAMBDA_PAPERS = 0.0  # PageRank weight, Papers panel (no dev gain >= 0.005, so off)
LAMBDA_LIBRARY, MU_LIBRARY = 0.0, 0.0  # PageRank and save prior, Library: no dev gain >= 0.005
LAMBDA_PEOPLE = 0.005  # member PageRank; no people relevance labels, so a small fixed weight
AUTHOR_BOOST = 0.01  # a member linked to an author of a top paper result

_DOCS = {
    "papers": """
        select p.id, concat_ws(' ', p.title, p.abstract, p.venue,
                               string_agg(pa.raw_name, ' ' order by pa.position))
        from papers p left join paper_authors pa on pa.paper_id = p.id
        where p.canonical group by p.id order by p.id""",
    "posts": """
        select p.id, concat_ws(' ', p.title, p.body, string_agg(c.body, ' ' order by c.created_at))
        from posts p left join comments c on c.post_id = p.id and not c.is_hidden
        where not p.is_hidden group by p.id order by p.id""",
    "people": """
        select u.id, concat_ws(' ', u.name, u.handle, u.bio, u.interests_text,
                               string_agg(distinct t.name, ' '))
        from users u left join user_topics ut on ut.user_id = u.id
        left join topics t on t.id = ut.topic_id
        where u.role <> 'admin' group by u.id order by u.id""",
    # RAG passages (F8): public paper and library text only
    "chunks": """
        select c.id, c.text from rag_chunks c join papers p on p.id = c.paper_id
        where p.canonical order by c.id""",
}
_SIGNATURE = {
    "papers": """select (select count(*) from papers where canonical),
                        (select max(updated_at) from papers),
                        (select count(*) from paper_authors)""",
    "posts": """select (select count(*) from posts where not is_hidden),
                       (select max(updated_at) from posts),
                       (select count(*) from comments), (select max(updated_at) from comments)""",
    "people": """select (select count(*) from users), (select max(updated_at) from users),
                        (select count(*) from user_topics)""",
    "chunks": """select (select count(*) from rag_chunks), (select max(updated_at) from rag_chunks),
                        (select count(*) from papers where canonical)""",
}


@dataclass
class _Cached:
    index: Bm25Index
    signature: tuple
    checked: float


_cache: dict[str, _Cached] = {}
_lock = threading.Lock()


def bm25_index(db: Session, name: str) -> Bm25Index:
    c, now = _cache.get(name), time.monotonic()
    if c and now - c.checked < CHECK_SECONDS:
        return c.index
    sig = tuple(db.execute(text(_SIGNATURE[name])).one())
    if c and c.signature == sig:
        c.checked = now
        return c.index
    with _lock:
        c = _cache.get(name)
        if c and c.signature == sig:
            return c.index
        rows = db.execute(text(_DOCS[name])).all()
        index = Bm25Index([r[0] for r in rows], [r[1] for r in rows])
        _cache[name] = _Cached(index, sig, now)
        return index


def embed_query(q: str) -> list[float]:
    return embeddings.embed([q])[0]


def _dense(db: Session, col, where: list, qvec: list[float]) -> list[uuid.UUID]:
    dist = col.cosine_distance(qvec)
    stmt = select(col.class_.id).where(col.isnot(None), dist < 1 - DENSE_MIN_SIM, *where)
    return list(db.scalars(stmt.order_by(dist).limit(K)))


# ---------- papers and the Chanakya library ----------


def paper_candidates(
    db: Session, q: str, qvec: list[float], library: bool = False
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """(BM25 ranking, dense ranking) over canonical papers; Library = papers saved at least once."""
    allowed = (
        set(db.scalars(select(Paper.id).where(Paper.canonical, Paper.save_count > 0)))
        if library
        else None
    )
    bm25 = [i for i, _ in bm25_index(db, "papers").search(q, K, allowed)]
    where = [Paper.canonical] + ([Paper.save_count > 0] if library else [])
    return bm25, _dense(db, Paper.embedding, where, qvec)


def paper_signals(db: Session, ids: set) -> tuple[dict, dict]:
    """PageRank percentile and a log save-count prior in [0, 1] for candidate papers."""
    if not ids:
        return {}, {}
    rows = db.execute(select(Paper.id, Paper.pagerank, Paper.save_count).where(Paper.id.in_(ids)))
    rows = rows.all()
    top = max((r.save_count for r in rows), default=0)
    pagerank = {r.id: r.pagerank or 0.0 for r in rows}
    prior = {r.id: math.log1p(r.save_count) / math.log1p(top) if top else 0.0 for r in rows}
    return pagerank, prior


def search_papers(db: Session, q: str, qvec: list[float], library: bool = False) -> list[Hit]:
    bm25, dense = paper_candidates(db, q, qvec, library)
    pagerank, prior = paper_signals(db, set(bm25) | set(dense))
    if library:
        return fuse(bm25, dense, pagerank, LAMBDA_LIBRARY, prior, MU_LIBRARY, DENSE_WEIGHT)
    return fuse(bm25, dense, pagerank, LAMBDA_PAPERS, dense_weight=DENSE_WEIGHT)


# ---------- people and posts ----------


def search_people(
    db: Session, q: str, qvec: list[float], author_of: dict[uuid.UUID, uuid.UUID] | None = None
) -> list[Hit]:
    """`author_of` maps member id -> a top paper result they are linked to as its author."""
    bm25 = [i for i, _ in bm25_index(db, "people").search(q, K)]
    dense = _dense(db, User.interest_embedding, [User.role != "admin"], qvec)
    ids = set(bm25) | set(dense)
    pagerank = dict(
        db.execute(select(User.id, User.pagerank).where(User.id.in_(ids))).all() if ids else []
    )
    hits = fuse(bm25, dense, {k: v or 0.0 for k, v in pagerank.items()}, LAMBDA_PEOPLE)
    if author_of:  # boost after fusion so the explain still shows the plain rrf
        for h in hits:
            if h.id in author_of:
                h.final += AUTHOR_BOOST
        hits.sort(key=lambda h: (-h.final, str(h.id)))
    return hits


def search_posts(db: Session, q: str, qvec: list[float]) -> list[Hit]:
    bm25 = [i for i, _ in bm25_index(db, "posts").search(q, K)]
    return fuse(bm25, _dense(db, Post.embedding, [~Post.is_hidden], qvec))
