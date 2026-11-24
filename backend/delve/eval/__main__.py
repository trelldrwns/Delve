import sys

from delve.core.logging import setup_logging
from delve.db.session import SessionLocal
from delve.ingest.bronze import get_store

RUNNERS = (
    "search", "dedup", "authors", "graph", "recs", "spikes", "spam", "rag", "topics", "ingest",
)  # fmt: skip

if __name__ == "__main__":
    setup_logging()
    args = sys.argv[1:]
    with SessionLocal() as db:
        if args == ["build-queries"]:
            from delve.eval import queries

            qs = queries.build(db, get_store())
            print(f"wrote {len(qs)} queries")
            sys.exit(0)
        names = args or list(RUNNERS)
        if bad := [n for n in names if n not in RUNNERS]:
            sys.exit(f"unknown runner(s): {', '.join(bad)}; choose from {', '.join(RUNNERS)}")
        for name in names:
            module = __import__(f"delve.eval.{name}", fromlist=["run"])
            out = module.run(db, get_store())
            print(f"\n## {name}")
            for row in out["table"]:
                print({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})
