"""python -m delve.ingest {seed --source snapshot|live | incremental | snapshot | stats}"""

import argparse
import json
import logging
from pathlib import Path

from delve.core.logging import setup_logging
from delve.core.settings import get_settings
from delve.db.session import SessionLocal
from delve.ingest import pipeline, snapshot, state
from delve.ingest.bronze import get_store

log = logging.getLogger("delve.ingest")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m delve.ingest")
    sub = p.add_subparsers(dest="cmd", required=True)
    seed = sub.add_parser("seed", help="load the seed corpus")
    seed.add_argument("--source", choices=["snapshot", "live"], default="snapshot")
    sub.add_parser("incremental", help="fetch only new or changed records")
    sub.add_parser("snapshot", help="write bronze to data/snapshots/seed_corpus")
    sub.add_parser("stats", help="print corpus counts and hash")
    args = p.parse_args()

    setup_logging()
    snap = Path(get_settings().snapshot_dir)
    if args.cmd == "seed" and args.source == "snapshot" and not (snap / snapshot.MANIFEST).exists():
        raise SystemExit(f"no snapshot in {snap}: run `make seed SOURCE=live` then `make snapshot`")
    store = get_store()
    with SessionLocal() as db:
        if args.cmd == "seed" and args.source == "live":
            out = pipeline.seed_live(db, store)
        elif args.cmd == "seed":
            out = pipeline.seed_snapshot(db, store)
        elif args.cmd == "incremental":
            out = pipeline.ingest_incremental(db, store)
        elif args.cmd == "snapshot":
            m = snapshot.write(store, snap)
            out = {"objects": len(m["objects"]), **m["responses_by_source"]}
        else:
            out = state.corpus_stats(db)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
