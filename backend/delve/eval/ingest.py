"""Ingestion (F4): idempotency, incremental vs full reprocess, rows per stage, dedup reduction.

Replays the committed snapshot on a scratch `delve_eval` database with `eval-bronze` /
`eval-silver` buckets, so the demo database and lakehouse are never touched:

1. base         fresh database, every snapshot object except the newest 10% per source
2. incremental  only the held-out 10% (what a nightly run sees), then the corpus passes
3. replay       every object again with the manifest intact (re-running the same night)
4. full         manifest cleared, every object re-parsed and re-loaded (warm database)

Idempotent = stages 2, 3 and 4 end with identical counts and corpus hash. Incremental time is
compared with a fresh full load (stages 1 + 2, which embeds every paper) and with the warm
reprocess (which re-embeds nothing, because content hashes are unchanged).
"""

import math
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.db.models import IngestManifest
from delve.db.reference import seed_reference
from delve.eval import common
from delve.ingest import pipeline, snapshot, state
from delve.ingest.bronze import Store, bronze_objects, source_of

DB_NAME = "delve_eval"
HOLDOUT = 0.1


def _admin(url: str, sql: str) -> None:
    base = url.replace("postgresql+psycopg://", "postgresql://").rsplit("/", 1)[0]
    with psycopg.connect(f"{base}/postgres", autocommit=True) as conn:
        conn.execute(sql)


@contextmanager
def _scratch(store: Store):
    """A migrated scratch database and empty eval buckets; dropped afterwards."""
    s = get_settings()
    url = s.database_url.rsplit("/", 1)[0] + f"/{DB_NAME}"
    _admin(url, f"drop database if exists {DB_NAME} with (force)")
    _admin(url, f"create database {DB_NAME}")
    subprocess.run(
        ["alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url},
        check=True,
        capture_output=True,
    )
    engine = create_engine(url)
    old = s.bronze_bucket, s.silver_bucket
    s.bronze_bucket, s.silver_bucket = "eval-bronze", "eval-silver"
    try:
        for b in (s.bronze_bucket, s.silver_bucket):
            store.ensure_bucket(b)
            store.remove_all(b)
        with Session(engine) as edb:
            seed_reference(edb)
            edb.commit()
            yield edb
    finally:
        s.bronze_bucket, s.silver_bucket = old
        engine.dispose()
        _admin(url, f"drop database if exists {DB_NAME} with (force)")


def _stage(edb: Session, store: Store, name: str, mode: str, keys: dict[str, list[str]]) -> dict:
    t0 = time.perf_counter()
    runs = [
        pipeline.run(edb, store, src, mode, lambda _id, ks=ks: ks) for src, ks in keys.items() if ks
    ]
    load_s = time.perf_counter() - t0
    stats = pipeline.finalize(edb, store)
    return {
        "stage": name,
        "objects": sum(len(ks) for ks in keys.values()),
        "records": sum(r.fetched for r in runs),
        "new": sum(r.new for r in runs),
        "updated": sum(r.updated for r in runs),
        "unchanged": sum(r.unchanged for r in runs),
        "failed": sum(r.failed for r in runs),
        "load_s": round(load_s, 2),
        "total_s": round(time.perf_counter() - t0, 2),
        **stats,
    }


def measure(edb: Session, store: Store, snapshot_dir: Path) -> dict:
    snapshot.restore(store, snapshot_dir)
    keys = bronze_objects(store)
    every = {src: sorted(k for k in keys if source_of(k) == src) for src in pipeline.ORDER}
    held = {src: ks[len(ks) - math.ceil(len(ks) * HOLDOUT) :] for src, ks in every.items()}
    base = {src: ks[: len(ks) - len(held[src])] for src, ks in every.items()}

    stages = [
        _stage(edb, store, "base (90%)", "full", base),
        _stage(edb, store, "incremental (new 10%)", "incremental", held),
        _stage(edb, store, "replay (same night)", "incremental", every),
    ]
    edb.execute(delete(IngestManifest))
    edb.commit()
    stages.append(_stage(edb, store, "full reprocess", "full", every))

    counted = [k for k in state.corpus_stats(edb) if k != "synthetic_sources"]
    ends = [{k: s[k] for k in counted} for s in stages[1:]]
    full, inc = stages[3], stages[1]
    # a fresh load embeds everything; a warm reprocess re-embeds nothing (hashes unchanged)
    fresh_s = stages[0]["total_s"] + inc["total_s"]
    return {
        "holdout": HOLDOUT,
        "stages": stages,
        "idempotent": all(e == ends[0] for e in ends),
        "full_reprocess_new_rows": full["new"],
        "fresh_load_s": round(fresh_s, 2),
        "incremental_speedup_vs_fresh_load": round(fresh_s / inc["total_s"], 2),
        "incremental_speedup_vs_warm_reprocess": round(full["total_s"] / inc["total_s"], 2),
        "rows_per_stage": {
            "bronze_objects": full["objects"],
            "silver_records": full["records"],
            "paper_sources": full["paper_sources"],
            "canonical_papers": full["papers"],
            "citations": full["citations"],
            "authors": full["authors"],
        },
        "dedup_reduction": round(1 - full["papers"] / full["paper_sources"], 4),
        "corpus_hash": full["corpus_hash"],
    }


def run(db: Session, store: Store) -> dict:
    with _scratch(store) as edb:
        result = measure(edb, store, Path(get_settings().snapshot_dir))
    # the demo corpus was loaded in one pass (plus plantings): same real records, same hash
    result["matches_demo_corpus"] = result["corpus_hash"] == state.corpus_stats(db)["corpus_hash"]
    cols = ("stage", "objects", "records", "new", "updated", "unchanged", "total_s", "papers")
    table = [{c: s[c] for c in cols} | {"hash": s["corpus_hash"][:12]} for s in result["stages"]]
    return common.write(db, "ingest", result, table)
