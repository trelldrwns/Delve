"""Canonicalisation (MAIN_PROMPT §8.2). Step 1 is exact IDs: the same DOI, arXiv ID, OpenAlex ID
or S2 ID means the same paper. Step 2 (MinHash + LSH) plugs into `near_duplicate` in phase 5."""

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from delve.db.models import Citation, Paper, PaperSource, PaperTopic, RagChunk

ID_FIELDS = ("doi", "arxiv_id", "openalex_id", "s2_id")
FIELDS = ("title", "abstract", "year", "venue", "language", *ID_FIELDS, "url", "pdf_url")


def near_duplicate(db: Session, w: dict) -> Paper | None:
    """Hook for the MinHash + LSH near-duplicate match (phase 5). Exact IDs only until then."""
    return None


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
        return near_duplicate(db, w)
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
    # derived rows are rebuilt for `keep` by the citation pass and the embedding job
    # (phase 4+ must also move saves and attachments here)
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
