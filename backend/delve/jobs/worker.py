"""APScheduler worker. Jobs are registered here as phases land (ingest, PageRank, recs, ...)."""

import logging
import time
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler

from delve.core.logging import setup_logging
from delve.db.session import SessionLocal
from delve.ingest.bronze import get_store
from delve.ingest.pipeline import ingest_incremental
from delve.jobs.run import run_jobs

log = logging.getLogger("delve.worker")
HEARTBEAT_FILE = Path("/tmp/delve-worker-heartbeat")  # read by the compose healthcheck


def heartbeat() -> None:
    HEARTBEAT_FILE.touch()
    log.info("worker heartbeat", extra={"job": "heartbeat", "ts_unix": int(time.time())})


def ingest_nightly() -> None:
    """Incremental ingestion, then the downstream jobs (embeddings -> dedup -> authors ->
    spam -> PageRank -> recs -> trends; phase 9 appends the warehouse)."""
    try:
        with SessionLocal() as db:
            store = get_store()
            ingest_incremental(db, store)
            run_jobs(db, store=store)
    except Exception:  # keep the scheduler alive; the run row records the failure
        log.exception("nightly ingest failed")


def main() -> None:
    setup_logging()
    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(heartbeat, "interval", minutes=5, id="heartbeat")
    scheduler.add_job(ingest_nightly, "cron", hour=2, minute=0, id="ingest_nightly")
    log.info("worker started", extra={"jobs": [j.id for j in scheduler.get_jobs()]})
    heartbeat()
    scheduler.start()


if __name__ == "__main__":
    main()
