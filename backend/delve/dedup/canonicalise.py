"""Canonicalisation (MAIN_PROMPT §8.2). Step 1, at load time: the same DOI, arXiv ID, OpenAlex
ID or S2 ID means the same paper. Step 2, `sweep`: MinHash + LSH near-duplicates over every
canonical paper, run by ingestion's `finalize` and by the nightly job."""

import logging
import time
from collections import defaultdict

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from delve.db.models import (
    Citation,
    Paper,
    PaperAuthor,
    PaperSource,
    PaperTopic,
    PostAttachment,
    RagChunk,
    Save,
)
from delve.dedup import minhash
from delve.dedup.names import parse_name

log = logging.getLogger("delve.dedup")

ID_FIELDS = ("doi", "arxiv_id", "openalex_id", "s2_id")
FIELDS = ("title", "abstract", "year", "venue", "language", *ID_FIELDS, "url", "pdf_url")


def find_canonical(db: Session, w: dict) -> Paper | None:
    conds = [getattr(Paper, f) == w[f] for f in ID_FIELDS if w.get(f)]
    matches = (
        db.scalars(
            select(Paper)
            .where(Paper.canonical, or_(*conds))
            .order_by(Paper.created_at, Paper.title, Paper.id)
        ).all()
        if conds
        else []
    )
    if not matches:
        return None  # near-duplicates without shared IDs are merged by `sweep`
    keep, *dups = matches
    for d in dups:  # this record's IDs bridge two papers we held separately
        merge_into(db, d, keep)
    return keep


def merge_into(db: Session, dup: Paper, keep: Paper) -> None:
    """Fold `dup` into `keep`. The dup row stays (canonical=false, merged_into) and every
    source row moves to `keep`, so the card lists all sources."""
    before = (keep.title, keep.abstract)
    for f in FIELDS:
        if getattr(keep, f) is None and getattr(dup, f) is not None:
            setattr(keep, f, getattr(dup, f))
    keep.cited_by_count = max(keep.cited_by_count or 0, dup.cited_by_count or 0)
    dup.canonical, dup.merged_into = False, keep.id
    db.execute(update(Paper).where(Paper.merged_into == dup.id).values(merged_into=keep.id))
    db.execute(update(PaperSource).where(PaperSource.paper_id == dup.id).values(paper_id=keep.id))
    db.execute(
        update(PostAttachment).where(PostAttachment.paper_id == dup.id).values(paper_id=keep.id)
    )
    # a member who saved both copies keeps one save per collection
    db.execute(
        text(
            "update saves s set paper_id = :keep where s.paper_id = :dup and not exists ("
            "select 1 from saves k where k.user_id = s.user_id and k.paper_id = :keep "
            "and k.collection_id is not distinct from s.collection_id)"
        ),
        {"keep": keep.id, "dup": dup.id},
    )
    db.execute(delete(Save).where(Save.paper_id == dup.id))
    keep.save_count = db.scalar(select(func.count()).where(Save.paper_id == keep.id)) or 0
    dup.save_count = 0
    # derived rows are rebuilt for `keep` by the citation pass and the embedding job
    db.execute(
        delete(Citation).where(or_(Citation.citing_id == dup.id, Citation.cited_id == dup.id))
    )
    db.execute(delete(RagChunk).where(RagChunk.paper_id == dup.id))
    if (keep.title, keep.abstract) != before:
        reset_text_derivatives(db, keep)


def reset_text_derivatives(db: Session, paper: Paper) -> None:
    """Title or abstract changed: the embedding job recomputes the vector, chunks and topics."""
    paper.embedding = None
    db.execute(delete(RagChunk).where(RagChunk.paper_id == paper.id))
    db.execute(delete(PaperTopic).where(PaperTopic.paper_id == paper.id))


def sweep(db: Session, threshold: float = minhash.VERIFY_THRESHOLD) -> dict:
    """Merge near-duplicate canonical papers. In each group the keeper is a real (non-synthetic)
    record before a planted one, then the oldest, so removing synthetic data never deletes a
    real paper's sources."""
    t0 = time.perf_counter()
    papers = db.scalars(select(Paper).where(Paper.canonical)).all()
    surnames: dict = defaultdict(set)
    for pid, raw in db.execute(
        select(PaperAuthor.paper_id, PaperAuthor.raw_name)
        .join(Paper, Paper.id == PaperAuthor.paper_id)
        .where(Paper.canonical)
    ):
        surnames[pid].add(parse_name(raw).surname)
    records = [minhash.Record(p.id, p.title, p.abstract, p.year, surnames[p.id]) for p in papers]
    by_id = {p.id: p for p in papers}
    merged = 0
    for group in minhash.groups(minhash.duplicate_pairs(records, threshold)):
        keep, *dups = sorted(
            (by_id[i] for i in group), key=lambda p: (p.is_synthetic, p.created_at, str(p.id))
        )
        for d in dups:
            merge_into(db, d, keep)
            merged += 1
    db.commit()
    stats = {"papers": len(papers), "merged": merged, "ms": int((time.perf_counter() - t0) * 1000)}
    log.info("dedup sweep", extra=stats)
    return stats
