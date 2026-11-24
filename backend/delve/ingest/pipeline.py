"""Ingestion runs (F4): extract -> bronze -> silver -> Postgres, then the corpus-wide passes.

seed_live         first pull: every topic, arXiv categories, one-hop citation expansion, S2, RSS
ingest_incremental nightly: only records new or changed since each source's watermark
seed_snapshot     offline: replay the committed bronze snapshot through the same pipeline
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.db.models import IngestRun, Paper, PaperSource
from delve.dedup import authors, canonicalise
from delve.ingest import load, silver, snapshot, state
from delve.ingest.bronze import Store, source_of
from delve.ingest.load import Counts
from delve.ingest.sources.arxiv import Arxiv
from delve.ingest.sources.base import RetryableStatus, redact
from delve.ingest.sources.openalex import OpenAlex
from delve.ingest.sources.rss import Rss
from delve.ingest.sources.semantic_scholar import SemanticScholar

log = logging.getLogger("delve.ingest")
ORDER = ("openalex", "arxiv", "semantic_scholar", "rss")  # S2 after the sources it enriches


def _config(name: str) -> dict:
    return yaml.safe_load((Path(get_settings().config_dir) / name).read_text())


def topics() -> list[str]:
    return [t for s in _config("schools_topics.yaml")["schools"] for t in s["topics"]]


def process(db: Session, store: Store, keys: list[str], run_id, counts: Counts) -> None:
    """bronze -> silver -> Postgres, one object per transaction; the manifest skips done objects."""
    bucket = get_settings().bronze_bucket
    for key in keys:
        if state.is_processed(db, key):
            continue
        before = replace(counts)
        try:
            works, auths, _ = silver.transform(store, key)
            load.load_works(db, works.to_pylist(), auths.to_pylist(), counts)
            raw_sha = hashlib.sha256(store.get(bucket, key)).hexdigest()
            state.mark_processed(db, key, source_of(key), run_id, raw_sha)
            db.commit()
        except Exception:
            db.rollback()
            for k, v in asdict(before).items():  # drop the half-loaded object's counts
                setattr(counts, k, v)
            counts.failed += 1
            log.exception("bronze object failed", extra={"key": key})


def run(db: Session, store: Store, source: str, mode: str, fetch: Callable[[str], list[str]]):
    """One `ingest_runs` row: fetch writes bronze and returns keys, then they're processed."""
    t0 = time.perf_counter()
    r = IngestRun(source=source, mode=mode)
    db.add(r)
    db.commit()
    counts = Counts()
    try:
        process(db, store, fetch(str(r.id)), r.id, counts)
        r.status = "ok" if not counts.failed else "partial"
    except Exception as e:
        db.rollback()
        r.status, r.error = "failed", redact(repr(e))[:2000]
        log.error("ingest run failed", extra={"source": source, "error": r.error})
    for k, v in asdict(counts).items():
        setattr(r, k, v)
    r.finished_at = datetime.now(UTC)
    db.commit()
    log.info(
        "ingest run",
        extra={
            "source": source,
            "mode": mode,
            "status": r.status,
            **asdict(counts),
            "ms": int((time.perf_counter() - t0) * 1000),
        },
    )
    return r


def finalize(db: Session, store: Store) -> dict:
    """Corpus-wide passes after loading: near-duplicate merge, citations, embeddings, chunks,
    topics, author entity resolution, BM25 flag."""
    dedup = canonicalise.sweep(db)
    edges = load.rebuild_citations(db, silver.all_references(store))
    db.commit()
    embedded = load.embed_missing(db)
    chunks = load.chunk_missing(db)
    tagged = load.assign_topics(db)
    people = authors.resolve(db, store)
    state.mark_bm25_dirty(db)
    db.commit()
    stats = state.corpus_stats(db)
    log.info(
        "corpus",
        extra={
            "near_dup_merged": dedup["merged"],
            "new_edges": edges,
            "embedded": embedded,
            "new_chunks": chunks,
            "topic_tagged": tagged,
            "author_clusters": people["authors"],
            **stats,
        },
    )
    return stats


# ---------- source runs ----------


def _ok(*runs: IngestRun) -> bool:
    return all(r.status != "failed" for r in runs)


def _openalex(db, store, client, mode, since, cfg) -> bool:
    if not get_settings().openalex_api_key:
        log.warning("OPENALEX_API_KEY not set; skipping OpenAlex")
        return False

    def fetch(run_id: str) -> list[str]:
        oa = OpenAlex(store, run_id, client)
        for t in topics():
            oa.search(t, cfg["per_topic"], since)
        return oa.keys

    runs = [run(db, store, "openalex", mode, fetch)]
    if mode == "full":

        def expand(run_id: str) -> list[str]:
            oa = OpenAlex(store, run_id, client)
            missing = load.missing_references(db, silver.all_references(store), cfg["expansion"])
            oa.by_ids(missing)
            return oa.keys

        runs.append(run(db, store, "openalex", mode, expand))
    return _ok(*runs)


def _arxiv(db, store, client, mode, since, cfg) -> bool:
    """arXiv 429s in bursts: a category that exhausts its retries is skipped, the pages already
    in bronze still load, and the watermark stays put so the next run retries the window."""
    failed: list[str] = []

    def fetch(run_id: str) -> list[str]:
        ax = Arxiv(store, run_id, client)
        for cat in sorted(set(cfg["categories"].values())):
            try:
                ax.search(f"cat:{cat}", cfg["per_category"], since)
            except (httpx.HTTPError, RetryableStatus) as e:
                failed.append(cat)
                log.warning(
                    "arxiv category skipped", extra={"category": cat, "error": redact(repr(e))}
                )
        return ax.keys

    return _ok(run(db, store, "arxiv", mode, fetch)) and not failed


def _semantic_scholar(db, store, client, mode, cfg) -> bool:
    """Enrich papers with a DOI or arXiv ID and no S2 record yet (so reruns are incremental)."""

    def fetch(run_id: str) -> list[str]:
        no_s2 = ~exists().where(
            PaperSource.paper_id == Paper.id, PaperSource.source == "semantic_scholar"
        )
        rows = db.execute(
            select(Paper.doi, Paper.arxiv_id)
            .where(Paper.canonical, (Paper.doi.isnot(None)) | (Paper.arxiv_id.isnot(None)), no_s2)
            .order_by(Paper.cited_by_count.desc(), Paper.id)
            .limit(cfg["enrich_limit"])
        ).all()
        s2 = SemanticScholar(store, run_id, client)
        s2.batch([f"DOI:{d}" if d else f"ARXIV:{a}" for d, a in rows])
        return s2.keys

    return _ok(run(db, store, "semantic_scholar", mode, fetch))


def _rss(db, store, client, mode, feeds) -> bool:
    """Conditional GET per feed; ETag / Last-Modified live in ingest_state.cursor."""

    def fetch(run_id: str) -> list[str]:
        st = state.get_state(db, "rss")
        cache = json.loads(st.cursor or "{}")
        rss = Rss(store, run_id, client)
        for f in feeds:
            prev = cache.get(f["url"], {}) if mode == "incremental" else {}
            resp = rss.fetch(f["url"], prev.get("etag"), prev.get("modified"))
            if resp.status_code == 200:
                cache[f["url"]] = {
                    "etag": resp.headers.get("etag"),
                    "modified": resp.headers.get("last-modified"),
                }
        st.cursor = json.dumps(cache, sort_keys=True)
        db.commit()
        return rss.keys

    return _ok(run(db, store, "rss", mode, fetch))


def _ingest(db: Session, store: Store, client: httpx.Client | None, mode: str) -> dict:
    cfg = _config("sources.yaml")
    started = datetime.now(UTC).date().isoformat()
    marks = {s: state.get_state(db, s).watermark if mode == "incremental" else None for s in ORDER}
    ok = {
        "openalex": _openalex(db, store, client, mode, marks["openalex"], cfg["openalex"]),
        "arxiv": _arxiv(db, store, client, mode, marks["arxiv"], cfg["arxiv"]),
        "semantic_scholar": _semantic_scholar(db, store, client, mode, cfg["semantic_scholar"]),
        "rss": _rss(db, store, client, mode, _config("feeds.yaml")["feeds"]),
    }
    for s, good in ok.items():  # a failed or skipped source re-fetches from its old watermark
        if good:
            state.get_state(db, s).watermark = started
    db.commit()
    return finalize(db, store)


def seed_live(db: Session, store: Store, client: httpx.Client | None = None) -> dict:
    return _ingest(db, store, client, "full")


def ingest_incremental(db: Session, store: Store, client: httpx.Client | None = None) -> dict:
    return _ingest(db, store, client, "incremental")


def seed_snapshot(db: Session, store: Store, directory: Path | None = None) -> dict:
    """Upload the committed snapshot into bronze, then process every object, source by source."""
    directory = directory or Path(get_settings().snapshot_dir)
    snapshot.restore(store, directory)
    keys = snapshot.keys(directory)  # only the snapshot: bronze may hold later live pulls
    for source in ORDER:
        mine = [k for k in keys if source_of(k) == source]
        if mine:
            run(db, store, source, "full", lambda _run_id, mine=mine: mine)
    return finalize(db, store)
