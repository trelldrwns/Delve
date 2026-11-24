"""Shared runner plumbing: run metadata, result files, the summary tables, metric helpers.

eval/results/<component>.json   full result with metadata (git SHA, corpus hash, seed, time)
eval/results/summary.json       {component: headline table rows}
eval/results/summary.md         the same tables in Markdown (pasted into the report)
eval/results/figures/*.png      figures
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.ingest import state

SEED = 42


def results_dir() -> Path:
    d = Path(get_settings().eval_dir) / "results"
    (d / "figures").mkdir(parents=True, exist_ok=True)
    return d


def datasets_dir() -> Path:
    return Path(get_settings().eval_dir) / "datasets"


def meta(db: Session) -> dict:
    return {
        "git_sha": get_settings().git_sha or "unknown",
        "corpus_hash": state.corpus_stats(db)["corpus_hash"],
        "seed": SEED,
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def write(db: Session, component: str, result: dict, table: list[dict]) -> dict:
    """Write <component>.json and refresh summary.{json,md}. `table` is the headline rows."""
    d = results_dir()
    out = {"meta": meta(db), "table": table, **result}
    (d / f"{component}.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    summary_path = d / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    summary[component] = {"meta": out["meta"], "table": table}
    summary_path.write_text(json.dumps(dict(sorted(summary.items())), indent=2) + "\n")
    (d / "summary.md").write_text(_markdown(summary))
    return out


def _markdown(summary: dict) -> str:
    lines = ["# Evaluation summary", "", "Regenerate with `make eval`.", ""]
    for name, s in summary.items():
        m = s["meta"]
        lines += [f"## {name}", "", f"git `{m['git_sha']}` · corpus `{m['corpus_hash'][:12]}` · "
                  f"seed {m['seed']} · {m['timestamp']}", ""]  # fmt: skip
        rows = s["table"]
        if rows:
            cols = list(rows[0])
            lines += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            lines += ["| " + " | ".join(_fmt(r.get(c)) for c in cols) + " |" for r in rows]
        lines.append("")
    return "\n".join(lines)


def _fmt(v) -> str:
    return f"{v:.3f}" if isinstance(v, float) else "–" if v is None else str(v)


# ---------- metrics ----------


def ndcg_at(ranked: list, relevant: set, k: int = 10) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ranked[:k]) if x in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def mrr(ranked: list, relevant: set) -> float:
    return next((1 / (i + 1) for i, x in enumerate(ranked) if x in relevant), 0.0)


def recall_at(ranked: list, relevant: set, k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0}


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def percentile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(math.ceil(q * len(s))) - 1)] if s else 0.0
