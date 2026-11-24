"""Passage retrieval for Ask Delve (MAIN_PROMPT §8.7 steps 1-3).

Reuses the F5 hybrid retrieval over `rag_chunks`: BM25 (in-process index, `search.service`) and
dense (pgvector cosine), fused with the same weighted RRF as the Papers panel. The top 20 fused
chunks are cut to the top KEEP (no cross-encoder rerank: optional and cut).

Abstention: RRF is rank-based, so the best fused score is always about the same whether or not
anything relevant exists. The confidence signal is therefore the best dense cosine among the kept
passages; below ABSTAIN_SIM the assistant abstains. ABSTAIN_SIM is calibrated on the dev split of
`eval/datasets/rag_qa.jsonl` by `python -m delve.eval rag` (eval/results/rag.json).
"""

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.db.models import Paper, PaperAuthor, RagChunk
from delve.search import service
from delve.search.fusion import fuse

TOP, KEEP = 20, 6
ABSTAIN_SIM = 0.41  # from eval/results/rag.json (dev split); `production_matches_tuned` checks it


@dataclass
class Passage:
    n: int  # 1-based number used in the prompt and the [n] citations
    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    title: str
    year: int | None
    authors: list[str]
    venue: str | None
    text: str
    sim: float  # cosine(question, chunk)
    rrf: float

    def public(self) -> dict:
        d = asdict(self)
        d["chunk_id"], d["paper_id"] = str(self.chunk_id), str(self.paper_id)
        return d


def _dense(db: Session, qvec: list[float]) -> list[uuid.UUID]:
    dist = RagChunk.embedding.cosine_distance(qvec)
    canonical = select(Paper.id).where(Paper.canonical)
    stmt = select(RagChunk.id).where(
        RagChunk.embedding.isnot(None),
        RagChunk.paper_id.in_(canonical),
        dist < 1 - service.DENSE_MIN_SIM,
    )
    return list(db.scalars(stmt.order_by(dist).limit(service.K)))


def retrieve(db: Session, question: str, qvec: list[float], keep: int = KEEP) -> list[Passage]:
    bm25 = [i for i, _ in service.bm25_index(db, "chunks").search(question, service.K)]
    hits = fuse(bm25, _dense(db, qvec), dense_weight=service.DENSE_WEIGHT)[:TOP][:keep]
    if not hits:
        return []
    ids = [h.id for h in hits]
    sim = (1 - RagChunk.embedding.cosine_distance(qvec)).label("sim")
    rows = {
        r.id: r
        for r in db.execute(
            select(
                RagChunk.id,
                RagChunk.paper_id,
                RagChunk.text,
                sim,
                Paper.title,
                Paper.year,
                Paper.venue,
            )
            .join(Paper, Paper.id == RagChunk.paper_id)
            .where(RagChunk.id.in_(ids))
        )
    }
    authors: dict[uuid.UUID, list[str]] = {}
    for pid, name in db.execute(
        select(PaperAuthor.paper_id, PaperAuthor.raw_name)
        .where(PaperAuthor.paper_id.in_([r.paper_id for r in rows.values()]))
        .order_by(PaperAuthor.paper_id, PaperAuthor.position)
    ):
        authors.setdefault(pid, []).append(name)
    out = []
    for h in hits:
        r = rows.get(h.id)
        if r is None:
            continue
        out.append(
            Passage(
                len(out) + 1,
                r.id,
                r.paper_id,
                r.title,
                r.year,
                authors.get(r.paper_id, [])[:3],
                r.venue,
                r.text,
                float(r.sim or 0.0),
                h.rrf,
            )
        )
    return out


def should_abstain(passages: list[Passage], threshold: float | None = None) -> bool:
    t = ABSTAIN_SIM if threshold is None else threshold
    return not passages or max(p.sim for p in passages) < t
