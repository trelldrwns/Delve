"""python -m delve.synth [--seed 42] [--clear]"""

import argparse
import json
from pathlib import Path

from delve.core.logging import setup_logging
from delve.core.settings import get_settings
from delve.db.session import SessionLocal
from delve.ingest.bronze import get_store
from delve.synth import run


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m delve.synth")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--clear", action="store_true", help="only delete synthetic data")
    args = p.parse_args()
    setup_logging()
    s = get_settings()
    with SessionLocal() as db:
        if args.clear:
            run.clear(db, get_store())
            print("synthetic data removed")
            return
        out = run.generate(
            db, get_store(), args.seed, None, Path(s.ground_truth_dir), Path(s.figures_dir)
        )
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
