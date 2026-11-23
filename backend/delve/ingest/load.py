"""silver -> Postgres: paper_sources upsert, exact-ID canonicalisation into papers, authors and
aliases, in-corpus citations, embeddings and RAG chunks for new or changed papers only."""

import logging
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
import pyarrow as pa
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import (
    Author,
    AuthorAlias,
    Citation,
    Paper,
    PaperAuthor,
    PaperSource,
    PaperTopic,
    RagChunk,
    Topic,
)
from delve.dedup.canonicalise import FIELDS, find_canonical, reset_text_derivatives
from delve.text import embeddings
from delve.text.chunks import paper_chunks
from delve.text.normalise import normalise_name

log = logging.getLogger("delve.ingest.load")

# a richer source may overwrite fields; a poorer one only fills gaps
PRIORITY = {"openalex": 4, "semantic_scholar": 3, "arxiv": 2, "rss": 1, "user": 0}
AUTHOR_ID_COL = {"openalex": Author.openalex_id, "semantic_scholar": Author.s2_id}
EMBED_BATCH = 256
TOPICS_PER_PAPER, TOPIC_REL, TOPIC_MIN = 3, 0.85, 0.2


@dataclass
class Counts:
    fetched: int = 0
    new: int = 0
    updated: int = 0
    unchanged: int = 0
    failed: int = 0


def load_works(db: Session, works: list[dict], auths: list[dict], counts: Counts) -> None:
    by_work: dict[str, list[dict]] = defaultdict(list)
    for a in auths:
        by_work[a["source_id"]].append(a)
    for w in works:
        counts.fetched += 1
        ps = db.scalar(
            select(PaperSource).where(
                PaperSource.source == w["source"], PaperSource.source_id == w["source_id"]
            )
        )
        if ps and ps.content_hash == w["content_hash"]:
            counts.unchanged += 1
            continue
        paper = db.get(Paper, ps.paper_id) if ps else find_canonical(db, w)
        if paper is None:
            paper = Paper(
                kind=w["kind"],
                title=w["title"],
                cited_by_count=0,
                is_synthetic=bool(w.get("is_synthetic")),
            )
            db.add(paper)
            db.flush()
        merge_fields(db, paper, w)
        if ps:
            ps.content_hash, ps.bronze_key, ps.fetched_at = (
                w["content_hash"],
                w["bronze_key"],
                w["fetched_at"],
            )
            counts.updated += 1
        else:
            db.add(
                PaperSource(
                    paper_id=paper.id,
                    source=w["source"],
                    source_id=w["source_id"],
                    bronze_key=w["bronze_key"],
                    content_hash=w["content_hash"],
                    fetched_at=w["fetched_at"],
                    is_synthetic=bool(w.get("is_synthetic")),
                )
            )
            counts.new += 1
        write_authors(db, paper, w["source"], by_work.get(w["source_id"], []))
        db.flush()


def merge_fields(db: Session, paper: Paper, w: dict) -> None:
    held = db.scalars(select(PaperSource.source).where(PaperSource.paper_id == paper.id)).all()
    overwrite = PRIORITY[w["source"]] >= max((PRIORITY[s] for s in held), default=-1)
    before = (paper.title, paper.abstract)
    for f in FIELDS:
        v = w.get(f)
        if v is not None and (overwrite or getattr(paper, f) is None):
            setattr(paper, f, v)
    paper.cited_by_count = max(paper.cited_by_count or 0, w["cited_by_count"] or 0)
    if (paper.title, paper.abstract) != before:
        reset_text_derivatives(db, paper)


def write_authors(db: Session, paper: Paper, source: str, auths: list[dict]) -> None:
    # shortcut: the first source with authors owns the author list; phase 5 entity resolution
    # re-clusters authors from all sources
    has = db.scalar(select(exists().where(PaperAuthor.paper_id == paper.id)))
    if not auths or has:
        return
    for a in sorted(auths, key=lambda a: a["position"]):
        author = resolve_author(db, source, a)
        db.add(
            PaperAuthor(
                paper_id=paper.id,
                position=a["position"],
                author_id=author.id,
                raw_name=a["raw_name"],
            )
        )


def resolve_author(db: Session, source: str, a: dict) -> Author:
    """Hard IDs first (OpenAlex/S2 author ID, ORCID). Name-only sources (arXiv, RSS) fall back to
    an exact normalised-name match; phase 5 replaces this with full entity resolution."""
    norm = normalise_name(a["raw_name"])
    ext, col = a.get("author_ext_id"), AUTHOR_ID_COL.get(source)
    author = None
    if ext and col is not None:
        author = db.scalar(select(Author).where(col == ext).limit(1))
    if author is None and a.get("orcid"):
        author = db.scalar(select(Author).where(Author.orcid == a["orcid"]).limit(1))
    if author is None and not ext:
        author = db.scalar(
            select(Author)
            .join(AuthorAlias, AuthorAlias.author_id == Author.id)
            .where(AuthorAlias.normalised == norm)
            .order_by(Author.created_at, Author.id)
            .limit(1)
        )
    if author is None:
        author = Author(canonical_name=a["raw_name"])
        db.add(author)
    if ext and col is not None and getattr(author, col.key) is None:
        setattr(author, col.key, ext)
    if a.get("orcid") and author.orcid is None:
        author.orcid = a["orcid"]
    db.flush()
    alias_exists = select(
        exists().where(
            AuthorAlias.author_id == author.id,
            AuthorAlias.raw_name == a["raw_name"],
            AuthorAlias.source == source,
        )
    )
    if not db.scalar(alias_exists):
        db.add(
            AuthorAlias(author_id=author.id, raw_name=a["raw_name"], normalised=norm, source=source)
        )
    return author


def rebuild_citations(db: Session, refs: pa.Table) -> int:
    """Insert in-corpus edges (citing -> cited, canonical papers). Idempotent."""
    ids = dict(
        db.execute(
            select(Paper.openalex_id, func.coalesce(Paper.merged_into, Paper.id)).where(
                Paper.openalex_id.isnot(None)
            )
        ).all()
    )
    citing, cited = (
        refs.column("source_id").to_pylist(),
        refs.column("cited_openalex_id").to_pylist(),
    )
    edges = sorted(
        {(ids[a], ids[b]) for a, b in zip(citing, cited, strict=True) if a in ids and b in ids}
        - {(p, p) for p in ids.values()}
    )
    for i in range(0, len(edges), 5000):
        rows = [{"citing_id": a, "cited_id": b} for a, b in edges[i : i + 5000]]
        db.execute(insert(Citation).values(rows).on_conflict_do_nothing())
    return len(edges)


def missing_references(db: Session, refs: pa.Table, limit: int) -> list[str]:
    """The OpenAlex IDs our corpus cites most often but doesn't hold yet (one-hop expansion)."""
    have = set(db.scalars(select(Paper.openalex_id).where(Paper.openalex_id.isnot(None))))
    counts = Counter(c for c in refs.column("cited_openalex_id").to_pylist() if c and c not in have)
    return [w for w, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]


def paper_text(p: Paper) -> str:
    return paper_chunks(p.title, p.abstract, "paper")[0]


def embed_missing(db: Session) -> int:
    """Embed canonical papers that have no vector (new, or title/abstract changed)."""
    done = 0
    while papers := db.scalars(
        select(Paper)
        .where(Paper.canonical, Paper.embedding.is_(None))
        .order_by(Paper.id)
        .limit(EMBED_BATCH)
    ).all():
        for p, v in zip(papers, embeddings.embed([paper_text(p) for p in papers]), strict=True):
            p.embedding = v
        db.commit()
        done += len(papers)
    return done


def chunk_missing(db: Session) -> int:
    """RAG chunks for embedded canonical papers that have none. An abstract is one chunk and
    reuses the paper vector; longer article text is split and embedded per window."""
    done = 0
    no_chunks = ~exists().where(RagChunk.paper_id == Paper.id)
    while papers := db.scalars(
        select(Paper)
        .where(Paper.canonical, Paper.embedding.isnot(None), no_chunks)
        .order_by(Paper.id)
        .limit(EMBED_BATCH)
    ).all():
        for p in papers:
            texts = paper_chunks(p.title, p.abstract, p.kind)
            vecs = [p.embedding] if texts == [paper_text(p)] else embeddings.embed(texts)
            for i, (t, v) in enumerate(zip(texts, vecs, strict=True)):
                db.add(RagChunk(paper_id=p.id, chunk_ix=i, text=t, embedding=v))
            done += len(texts)
        db.commit()
    return done


def assign_topics(db: Session) -> int:
    """paper_topics for embedded canonical papers that have none: cosine of the paper vector
    against each topic-name vector. The best topic always; up to 3 within 85% of the best."""
    missing = db.scalars(select(Topic).where(Topic.embedding.is_(None)).order_by(Topic.slug)).all()
    for t, v in zip(missing, embeddings.embed([t.name for t in missing]), strict=True):
        t.embedding = v
    db.flush()
    topics = db.execute(select(Topic.id, Topic.embedding).order_by(Topic.slug)).all()
    if not topics:
        return 0
    tids = [t for t, _ in topics]
    mat = np.array([e for _, e in topics], dtype=np.float32)
    none = ~exists().where(PaperTopic.paper_id == Paper.id)
    papers = db.execute(
        select(Paper.id, Paper.embedding)
        .where(Paper.canonical, Paper.embedding.isnot(None), none)
        .order_by(Paper.id)
    ).all()
    rows = []
    for pid, e in papers:
        sims = mat @ np.asarray(e, dtype=np.float32)
        order = np.argsort(-sims, kind="stable")[:TOPICS_PER_PAPER]
        floor = max(TOPIC_MIN, TOPIC_REL * float(sims[order[0]]))
        for k, i in enumerate(order):
            if k == 0 or sims[i] >= floor:
                rows.append({"paper_id": pid, "topic_id": tids[i], "score": float(sims[i])})
    for i in range(0, len(rows), 5000):
        db.execute(insert(PaperTopic).values(rows[i : i + 5000]).on_conflict_do_nothing())
    db.commit()
    return len(papers)
