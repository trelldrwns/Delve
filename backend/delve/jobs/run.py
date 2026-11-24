"""Downstream jobs, in the nightly order (MAIN_PROMPT §F4 schedule). Each writes an
`ingest_runs` row (source `job:<name>`) so Pipeline health shows them next to ingestion.

python -m delve.jobs            all jobs
python -m delve.jobs pagerank   just one (or several, in the given order)

BM25 is not a job here: the API rebuilds its in-process indexes when the rows change
(`search/service.py`), so there is no file for a job to write.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from delve import warehouse
from delve.db.models import IngestRun
from delve.dedup import authors, canonicalise
from delve.graph import pagerank
from delve.ingest import load, silver
from delve.ingest.bronze import Store, get_store
from delve.ingest.sources.base import redact
from delve.recs import job as recs_job
from delve.search import embed
from delve.spam import job as spam_job
from delve.trends import job as trends_job

log = logging.getLogger("delve.jobs")


def _embeddings(db: Session, store: Store) -> dict:
    return {
        "papers": load.embed_missing(db),
        "posts": embed.embed_missing_posts(db),
        "users": embed.embed_missing_users(db),
    }


def _dedup(db: Session, store: Store) -> dict:
    out = canonicalise.sweep(db)
    out["citations_added"] = load.rebuild_citations(db, silver.all_references(store))
    db.commit()
    return out


JOBS: dict[str, Callable[[Session, Store], dict]] = {
    "embeddings": _embeddings,
    "dedup": _dedup,
    "authors": authors.resolve,
    "spam": spam_job.run,  # before PageRank: its spam guard reads the flags
    "pagerank": lambda db, store: pagerank.run(db),
    "recs": recs_job.run,
    "trends": trends_job.run,
    "warehouse": warehouse.run,  # last: gold snapshots everything the jobs above wrote
}


def run_jobs(db: Session, names: list[str] | None = None, store: Store | None = None) -> dict:
    store = store or get_store()
    results = {}
    for name in names or list(JOBS):
        t0 = time.perf_counter()
        r = IngestRun(source=f"job:{name}", mode="full")
        db.add(r)
        db.commit()
        try:
            results[name] = JOBS[name](db, store)
            r.status = "ok"
        except Exception as e:  # one failed job doesn't stop the chain
            db.rollback()
            r.status, r.error = "failed", redact(repr(e))[:2000]
            log.exception("job failed", extra={"job": name})
        r.finished_at = datetime.now(UTC)
        db.commit()
        log.info("job", extra={"job": name, "status": r.status, "ms": _ms(t0)})
    return results


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)
