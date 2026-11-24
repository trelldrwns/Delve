import json
import sys

from delve.core.logging import setup_logging
from delve.db.session import SessionLocal
from delve.jobs.run import JOBS, run_jobs

if __name__ == "__main__":
    setup_logging()
    names = sys.argv[1:] or None
    if names and (bad := [n for n in names if n not in JOBS]):
        sys.exit(f"unknown job(s): {', '.join(bad)}; choose from {', '.join(JOBS)}")
    with SessionLocal() as db:
        print(json.dumps(run_jobs(db, names), indent=2, default=str))
