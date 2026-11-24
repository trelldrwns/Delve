"""Search evaluation (MAIN_PROMPT §9): nDCG@10, MRR, Recall@10/50 and latency on
`eval/datasets/queries.jsonl`.

Ablations: BM25 only · dense only · hybrid (RRF) · weighted RRF · hybrid + PageRank. The dense
weight w, the PageRank weight lambda and the Library weights (lambda, mu) are picked on the 20 dev
queries only, in that order; every headline number is on the 30 test queries. The Library
panel is scored against each query's relevant papers that members have saved.
"""

import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.db.models import Paper, User  # noqa: E402
from delve.eval import queries  # noqa: E402
from delve.eval.common import (  # noqa: E402
    mean,
    mrr,
    ndcg_at,
    percentile,
    recall_at,
    results_dir,
    write,
)
from delve.ingest.bronze import Store  # noqa: E402
from delve.search import service  # noqa: E402
from delve.search.fusion import fuse  # noqa: E402

DENSE_WEIGHTS = [1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0]
LAMBDAS = [0.0, 0.001, 0.002, 0.005, 0.01, 0.02]
MUS = [0.0, 0.001, 0.002, 0.005, 0.01]
MIN_GAIN = 0.005  # nDCG@10 a tuned weight must add on dev to be adopted (noise floor, 20 queries)


def metrics(ranked: list, rel: set) -> dict:
    return {
        "ndcg@10": ndcg_at(ranked, rel),
        "mrr": mrr(ranked, rel),
        "recall@10": recall_at(ranked, rel, 10),
        "recall@50": recall_at(ranked, rel, 50),
    }


def averaged(rows: list[dict]) -> dict:
    return {k: mean([r[k] for r in rows]) for k in rows[0]} if rows else {}


def run(db: Session, store: Store) -> dict:
    qs = queries.load()
    key_of = dict(
        db.execute(
            select(Paper.id, Paper.openalex_id).where(
                Paper.canonical, Paper.openalex_id.isnot(None)
            )
        ).all()
    )
    saved_ids = db.scalars(select(Paper.id).where(Paper.save_count > 0))
    saved = {f"openalex:{key_of[p]}" for p in saved_ids if p in key_of}

    def keys(ids: list) -> list:
        return [f"openalex:{key_of[i]}" for i in ids if i in key_of]

    cands = []  # per query: retriever lists and signals, computed once
    for q in qs:
        qvec = service.embed_query(q["query"])
        bm25, dense = service.paper_candidates(db, q["query"], qvec)
        lb, ld = service.paper_candidates(db, q["query"], qvec, library=True)
        pr, prior = service.paper_signals(db, set(bm25) | set(dense) | set(lb) | set(ld))
        cands.append((q, bm25, dense, lb, ld, pr, prior))

    def score(split, w=1.0, lam=0.0, mu=0.0, library=False, which="fused") -> dict:
        rows = []
        for q, bm25, dense, lb, ld, pr, prior in cands:
            rel = set(q["relevant"]) & saved if library else set(q["relevant"])
            if q["split"] != split or not rel:
                continue
            b, d = (lb, ld) if library else (bm25, dense)
            if which == "bm25":
                ranked = b
            elif which == "dense":
                ranked = d
            else:
                ranked = [h.id for h in fuse(b, d, pr, lam, prior, mu, w)]
            rows.append(metrics(keys(ranked), rel))
        return averaged(rows) | {"queries": len(rows)}

    def pick(grid: list, f, neutral) -> tuple:
        """Best dev nDCG@10; a non-neutral value must beat the neutral one by MIN_GAIN."""
        dev = {x: f(x)["ndcg@10"] for x in grid}
        best = max(grid, key=lambda x: dev[x])
        return (best if dev[best] - dev[neutral] >= MIN_GAIN else neutral), dev

    # tuning: dev queries only
    w, dev_w = pick(DENSE_WEIGHTS, lambda x: score("dev", x), 1.0)
    lam, dev_lam = pick(LAMBDAS, lambda x: score("dev", w, x), 0.0)
    lib_grid = [(a, b) for a in LAMBDAS for b in MUS]
    (lam_l, mu), dev_lib = pick(lib_grid, lambda x: score("dev", w, *x, library=True), (0.0, 0.0))

    papers = {
        "BM25 only": score("test", which="bm25"),
        "Dense only": score("test", which="dense"),
        "Hybrid (RRF)": score("test"),
        f"Hybrid (weighted RRF, w={w})": score("test", w),
        f"Hybrid + PageRank (w={w}, λ={lam})": score("test", w, lam),
        "Hybrid + PageRank (λ=0.005, fixed)": score("test", w, 0.005),
    }
    library = {
        "BM25 only": score("test", which="bm25", library=True),
        "Dense only": score("test", which="dense", library=True),
        f"Hybrid (w={w})": score("test", w, library=True),
        "+ PageRank (λ=0.005)": score("test", w, 0.005, library=True),
        "+ save prior (μ=0.005)": score("test", w, 0.0, 0.005, library=True),
        f"Tuned (λ={lam_l}, μ={mu})": score("test", w, lam_l, mu, library=True),
    }
    latency = _latency(db, qs)
    table = [{"panel": "Papers", "method": m, **_round(v)} for m, v in papers.items()]
    table += [{"panel": "Library", "method": m, **_round(v)} for m, v in library.items()]
    _figure(papers, dev_lam)
    tuned = {"dense_weight": w, "lambda": lam, "library_lambda": lam_l, "library_mu": mu}
    production = {
        "dense_weight": service.DENSE_WEIGHT,
        "lambda": service.LAMBDA_PAPERS,
        "library_lambda": service.LAMBDA_LIBRARY,
        "library_mu": service.MU_LIBRARY,
    }
    return write(
        db,
        "search",
        {
            "tuned_on_dev": tuned,
            "production": production,
            "production_matches_tuned": tuned == production,
            "dev_ndcg": {
                "dense_weight": dev_w,
                "lambda": dev_lam,
                "library": {f"{a},{b}": v for (a, b), v in dev_lib.items()},
            },  # fmt: skip
            "latency_ms": latency,
            "papers_test": papers,
            "library_test": library,
        },
        table
        + [
            {
                "panel": "All four panels",
                "method": "API latency (ms)",
                "p50": latency["p50"],
                "p95": latency["p95"],
            }
        ],  # fmt: skip
    )


def _round(v: dict) -> dict:
    return {k: round(x, 4) if isinstance(x, float) else x for k, x in v.items()}


def _latency(db: Session, qs: list[dict]) -> dict:
    """Full `/api/search?panel=all` round trips in-process (no network), after one warm-up."""
    from delve.api import search as search_api
    from delve.core.deps import current_user
    from delve.main import app

    user = db.scalar(select(User).where(User.role == "student").order_by(User.handle))
    db.expunge(user)
    app.dependency_overrides[current_user] = lambda: user
    log_event = search_api.log_event
    search_api.log_event = lambda *a, **k: None  # eval traffic must not reach `events` (trends)
    try:
        c = TestClient(app)
        c.get("/api/search", params={"q": "warm up"})
        ms = []
        for q in qs:
            t0 = time.perf_counter()
            assert c.get("/api/search", params={"q": q["query"]}).status_code == 200
            ms.append((time.perf_counter() - t0) * 1000)
    finally:
        app.dependency_overrides.pop(current_user, None)
        search_api.log_event = log_event
    return {"p50": round(percentile(ms, 0.5), 1), "p95": round(percentile(ms, 0.95), 1),
            "max": round(max(ms), 1), "n": len(ms)}  # fmt: skip


def _figure(papers: dict, dev_lambda: dict) -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    names = list(papers)
    a.barh(names[::-1], [papers[n]["ndcg@10"] for n in names][::-1], color="#6b6b6b")
    a.set_xlabel("nDCG@10 (test, 30 queries)")
    a.set_xlim(0, 1)
    xs = list(dev_lambda)
    b.plot(xs, [dev_lambda[x] for x in xs], marker="o", color="#AC8500")
    b.set_xscale("symlog", linthresh=0.001)
    b.set_xlabel("PageRank weight λ")
    b.set_ylabel("nDCG@10 (dev, 20 queries)")
    fig.tight_layout()
    fig.savefig(results_dir() / "figures" / "search_ablation.png", dpi=130)
    plt.close(fig)
