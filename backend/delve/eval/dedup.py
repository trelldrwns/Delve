"""Near-duplicate evaluation (MAIN_PROMPT §8.2 step 4) against `ground_truth/duplicates.csv`.

Every paper row keeps its own title, abstract, year and authors after a merge, so the runner
re-scores the corpus from scratch, ignoring the merges the sweep already made.

Truth     planted record -> the real paper it copies; rows sharing a DOI / arXiv / OpenAlex / S2 ID
Recall    planted records whose predicted group contains their real paper (the 12
          `different_source_id` records share an ID, so the exact-ID step merges them at load for
          every method: recall is reported over the 68 that need near-duplicate matching, and
          over all 80)
Precision predicted pairs (beyond exact IDs) that are true; pairs between two real papers count
          as false positives, and are listed, because many are genuine duplicate records in
          OpenAlex rather than errors
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.core.settings import get_settings  # noqa: E402
from delve.db.models import Paper, PaperAuthor  # noqa: E402
from delve.dedup import minhash  # noqa: E402
from delve.dedup.names import UnionFind, norm, parse_name  # noqa: E402
from delve.eval.common import results_dir, write  # noqa: E402
from delve.ingest.bronze import Store  # noqa: E402

THRESHOLDS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
ID_FIELDS = ("doi", "arxiv_id", "openalex_id", "s2_id")


def run(db: Session, store: Store) -> dict:
    truth_rows = list(
        csv.DictReader((Path(get_settings().ground_truth_dir) / "duplicates.csv").open())
    )
    papers = db.scalars(select(Paper).order_by(Paper.id)).all()
    surnames: dict = {}
    for pid, raw in db.execute(select(PaperAuthor.paper_id, PaperAuthor.raw_name)):
        surnames.setdefault(pid, set()).add(parse_name(raw).surname)
    records = [minhash.Record(p.id, p.title, p.abstract, p.year, surnames.get(p.id, set()))
               for p in papers]  # fmt: skip
    by_id = {p.id: p for p in papers}

    # exact-ID groups: the step before near-duplicate matching, shared by every method
    same_id = UnionFind()
    first: dict = {}
    for p in papers:
        same_id.find(p.id)
        for f in ID_FIELDS:
            if v := getattr(p, f):
                if (f, v) in first:
                    same_id.union(first[(f, v)], p.id)
                else:
                    first[(f, v)] = p.id

    oa_row = {p.openalex_id: p.id for p in papers if p.openalex_id and not p.is_synthetic}
    planted_rows = {p.title: p.id for p in papers if p.is_synthetic}
    planted, exact_found = [], 0
    for t in truth_rows:
        target = oa_row.get(t["true_canonical_id"].split(":", 1)[1])
        if t["variant_type"] == "different_source_id":
            exact_found += 1  # its source row sits on the real paper since load (shared ID)
        elif target and (row := planted_rows.get(t["dup_title"])):
            planted.append((row, target, t["variant_type"]))
    truth = UnionFind()
    for p in papers:
        truth.union(p.id, same_id.find(p.id))
    for row, target, _ in planted:
        truth.union(row, target)

    def evaluate(pairs: list[tuple]) -> dict:
        pred = UnionFind()
        for p in papers:
            pred.union(p.id, same_id.find(p.id))
        new = [(a, b) for a, b in pairs if same_id.find(a) != same_id.find(b)]
        for a, b in new:
            pred.union(a, b)
        tp = sum(truth.find(a) == truth.find(b) for a, b in new)
        found = sum(pred.find(r) == pred.find(t) for r, t, _ in planted)
        by_type: dict = {}
        for r, t, v in planted:
            by_type.setdefault(v, [0, 0])
            by_type[v][0] += pred.find(r) == pred.find(t)
            by_type[v][1] += 1
        p = tp / len(new) if new else 1.0
        r = found / len(planted) if planted else 0.0
        out = {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0}
        out["recall_all_80"] = (found + exact_found) / (len(planted) + exact_found)
        out |= {"pairs": len(new), "true_pairs": tp, "found": found, "by_variant": by_type}
        out["false_pairs"] = [
            [by_id[a].title, by_id[b].title] for a, b in new if truth.find(a) != truth.find(b)
        ]
        return out

    exact_title: dict = {}
    for r in records:
        exact_title.setdefault(norm(r.title), []).append(r.id)
    baseline = evaluate([(g[0], x) for g in exact_title.values() for x in g[1:]])
    scored = minhash.scored_pairs(records)
    rec = {r.id: r for r in records}
    sweep = {}
    for t in THRESHOLDS:
        sweep[t] = evaluate([(a, b) for a, b, j in scored if minhash.verify(rec[a], rec[b], j, t)])
    raw = evaluate([(a, b) for a, b, j in scored if j >= minhash.VERIFY_THRESHOLD])
    best = max(THRESHOLDS, key=lambda t: (sweep[t]["f1"], -t))
    prod = sweep[minhash.VERIFY_THRESHOLD]

    def row(name: str, m: dict) -> dict:
        keep = ("precision", "recall", "f1", "recall_all_80")
        return {"method": name, **{k: round(m[k], 3) for k in keep}, "pairs": m["pairs"]}

    table = [
        row("Exact normalised title (baseline)", baseline),
        row(f"MinHash+LSH, no verification (J≥{minhash.VERIFY_THRESHOLD})", raw),
        row(f"MinHash+LSH + verify (production, J≥{minhash.VERIFY_THRESHOLD})", prod),
        row(f"MinHash+LSH + verify (best F1, J≥{best})", sweep[best]),
    ]
    _figure(sweep, baseline)
    return write(
        db,
        "dedup",
        {
            "planted_near_duplicates": len(planted),
            "planted_exact_id": exact_found,
            "candidates_from_lsh": len(scored),
            "sweep": {
                str(t): {k: v for k, v in m.items() if k != "false_pairs"} for t, m in sweep.items()
            },  # fmt: skip
            "baseline": baseline,
            "production": prod,
        },
        table,
    )


def _figure(sweep: dict, baseline: dict) -> None:
    fig, ax = plt.subplots(figsize=(5, 4))
    ts = sorted(sweep)
    ax.plot([sweep[t]["recall"] for t in ts], [sweep[t]["precision"] for t in ts], marker="o",
            color="#AC8500", label="MinHash + LSH + verify")  # fmt: skip
    for t in ts:
        ax.annotate(f"{t}", (sweep[t]["recall"], sweep[t]["precision"]), fontsize=7,
                    xytext=(3, 3), textcoords="offset points")  # fmt: skip
    ax.scatter([baseline["recall"]], [baseline["precision"]], color="#6b6b6b", marker="s",
               label="Exact title")  # fmt: skip
    ax.set_xlabel("Recall (68 planted near-duplicates)")
    ax.set_ylabel("Precision (predicted pairs)")
    ax.set_xlim(0, 1.05)
    ax.set_ylim(0, 1.05)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(results_dir() / "figures" / "dedup_pr.png", dpi=130)
    plt.close(fig)
