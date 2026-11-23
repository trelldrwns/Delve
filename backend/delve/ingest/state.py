"""Pipeline bookkeeping: watermarks (`ingest_state`), processed-object manifest, corpus stats."""

import hashlib
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import (
    Author,
    Citation,
    IngestManifest,
    IngestState,
    Paper,
    PaperSource,
    RagChunk,
)

BM25 = "bm25"  # ingest_state row whose cursor says the BM25 indexes need a rebuild


def get_state(db: Session, source: str) -> IngestState:
    st = db.get(IngestState, source)
    if st is None:
        st = IngestState(source=source)
        db.add(st)
        db.flush()
    return st


def is_processed(db: Session, key: str) -> bool:
    return db.get(IngestManifest, key) is not None


def mark_processed(db: Session, key: str, source: str, run_id: uuid.UUID, raw_sha: str) -> None:
    db.execute(
        insert(IngestManifest)
        .values(bronze_key=key, source=source, run_id=run_id, content_hash=raw_sha)
        .on_conflict_do_nothing(index_elements=["bronze_key"])
    )


def mark_bm25_dirty(db: Session) -> None:
    get_state(db, BM25).cursor = "dirty"


def corpus_stats(db: Session) -> dict:
    """Row counts plus a corpus hash over every real (source, source_id, content_hash),
    independent of generated UUIDs, so two loads of the same data hash identically. Synthetic
    plantings are counted but not hashed, so the seed hash survives `make synth`."""
    rows = db.execute(
        select(PaperSource.source, PaperSource.source_id, PaperSource.content_hash)
        .where(~PaperSource.is_synthetic)
        .order_by(PaperSource.source, PaperSource.source_id)
    ).all()
    h = hashlib.sha256("\n".join(f"{s}|{i}|{c}" for s, i, c in rows).encode()).hexdigest()

    def count(stmt) -> int:
        return db.scalar(stmt) or 0

    papers = count(select(func.count()).select_from(Paper).where(Paper.canonical))
    citations = count(select(func.count()).select_from(Citation))
    return {
        "papers": papers,
        "papers_with_abstract": count(
            select(func.count())
            .select_from(Paper)
            .where(Paper.canonical, Paper.abstract.isnot(None))
        ),
        "merged": count(select(func.count()).select_from(Paper).where(~Paper.canonical)),
        "paper_sources": len(rows),
        "authors": count(select(func.count()).select_from(Author)),
        "citations": citations,
        "avg_degree": round(2 * citations / papers, 3) if papers else 0.0,
        "embedded": count(
            select(func.count())
            .select_from(Paper)
            .where(Paper.canonical, Paper.embedding.isnot(None))
        ),
        "rag_chunks": count(select(func.count()).select_from(RagChunk)),
        "synthetic_sources": count(
            select(func.count()).select_from(PaperSource).where(PaperSource.is_synthetic)
        ),
        "corpus_hash": h,
    }
