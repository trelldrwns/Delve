"""Recommendations evaluation (MAIN_PROMPT §9).

Split       time split on saves. Test = the last 4 weeks; validation = the 4 weeks before.
            WARM weights are tuned on validation (World built from saves before the validation
            cut) and reported on test (World built from saves before the test cut).
            Leave-one-out (each member's latest save held out) is the check.
Data        synthetic saves only, so `make eval` gives the same numbers after `make synth`.
Relevant    the member's held-out saves (papers they had not saved before the cut).
Metrics     Hit@10, nDCG@10, catalogue coverage (distinct papers recommended / catalogue),
            intra-list diversity (1 - mean pairwise cosine of the 10 papers' embeddings).
Baselines   random (seeded) · global popularity · each blend component alone · blend.
Cold start  test members with 5+ earlier saves, their history cut to the latest 0/1/3/5 saves
            (declared topics, interest text and follows kept), so the same members are compared.
"""

import itertools
import random
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.eval.common import SEED, mean, ndcg_at, results_dir, write  # noqa: E402
from delve.ingest.bronze import Store  # noqa: E402
from delve.recs import papers as recs  # noqa: E402

K = 10
HOLDOUT = timedelta(weeks=4)
GRID = (0.0, 0.5, 1.0, 2.0)
COLD_KS = (0, 1, 3, 5)


def targets(w: recs.World, saves: list[recs.SaveRow], lo, hi) -> dict:
    held: dict = defaultdict(set)
    for s in saves:
        if lo <= s.ts < hi and s.paper_id in w.index and s.user_id in w.users:
            held[s.user_id].add(w.index[s.paper_id])
    out = {}
    for uid in sorted(held, key=str):
        h = held[uid] - {i for i, _ in w.users[uid].saves}
        if h:
            out[uid] = h
    return out


def ild(w: recs.World, items: list[int]) -> float:
    if len(items) < 2:
        return 0.0
    e = w.emb[items]
    s = e @ e.T
    n = len(items)
    return float(1 - (s.sum() - np.trace(s)) / (n * (n - 1)))


def score_lists(w: recs.World, ranked: dict, tg: dict) -> dict:
    users = sorted(tg, key=str)
    return {
        "Hit@10": mean([float(bool(set(ranked[u][:K]) & tg[u])) for u in users]),
        "nDCG@10": mean([ndcg_at(ranked[u], tg[u], K) for u in users]),
        "coverage": len({i for u in users for i in ranked[u][:K]}) / len(w.ids),
        "ILD": mean([ild(w, ranked[u][:K]) for u in users]),
        "users": len(users),
    }


def rank_all(w: recs.World, tg: dict) -> dict[str, dict]:
    rng = random.Random(SEED)
    methods = ["random", "popularity (global)", *recs.COMPONENTS, "blend"]
    out: dict[str, dict] = {m: {} for m in methods}
    for uid in sorted(tg, key=str):
        u = w.users[uid]
        excl = {i for i, _ in u.saves}
        comps = recs.components(w, u)
        out["random"][uid] = rng.sample([i for i in range(len(w.ids)) if i not in excl], K)
        out["popularity (global)"][uid] = recs.top_k(w.pop, excl, K)
        for c in recs.COMPONENTS:
            out[c][uid] = recs.top_k(comps[c], excl, K)
        out["blend"][uid] = recs.top_k(recs.blend(comps, recs.weights_for(len(u.saves))), excl, K)
    return out


def tune(w: recs.World, tg: dict) -> tuple[dict, float, list]:
    pre = []
    for uid in sorted(tg, key=str):
        u = w.users[uid]
        pre.append((recs.components(w, u), {i for i, _ in u.saves}, len(u.saves), tg[uid]))
    best, best_v, tried = None, -1.0, []
    for combo in itertools.product(GRID, repeat=len(recs.COMPONENTS)):
        if not any(combo):
            continue
        warm = dict(zip(recs.COMPONENTS, combo, strict=True))
        v = mean(
            [
                ndcg_at(recs.top_k(recs.blend(c, recs.weights_for(n, warm)), ex, K), t, K)
                for c, ex, n, t in pre
            ]
        )
        tried.append({**warm, "nDCG@10": v})
        if v > best_v + 1e-12:
            best, best_v = warm, v
    return best, best_v, sorted(tried, key=lambda r: -r["nDCG@10"])[:10]


def cold_start(w: recs.World, tg: dict) -> list[dict]:
    users = [u for u in sorted(tg, key=str) if len(w.users[u].saves) >= max(COLD_KS)]
    rows = []
    for k in COLD_KS:
        hits = {"blend": [], "popularity (global)": []}
        nd = {"blend": [], "popularity (global)": []}
        for uid in users:
            full = w.users[uid]
            u = replace(full, saves=full.saves[-k:] if k else [])
            excl = {i for i, _ in full.saves}
            ranked = {
                "blend": recs.top_k(
                    recs.blend(recs.components(w, u), recs.weights_for(k)), excl, K
                ),
                "popularity (global)": recs.top_k(w.pop, excl, K),
            }
            for m, r in ranked.items():
                hits[m].append(float(bool(set(r) & tg[uid])))
                nd[m].append(ndcg_at(r, tg[uid], K))
        for m in hits:
            rows.append({"method": m, "saves": k, "Hit@10": mean(hits[m]),
                         "nDCG@10": mean(nd[m]), "users": len(users)})  # fmt: skip
    return rows


def leave_one_out(db: Session, saves: list[recs.SaveRow]) -> dict:
    latest: dict = {}
    per_user: dict = defaultdict(set)
    for s in saves:
        per_user[s.user_id].add(s.paper_id)
        latest[s.user_id] = s  # saves are ordered by time
    held = {u: s.paper_id for u, s in latest.items() if len(per_user[u]) >= 2}
    train = [s for s in saves if held.get(s.user_id) != s.paper_id]
    now = max(s.ts for s in saves)
    w = recs.build(db, train, now)
    tg = {u: {w.index[p]} for u, p in held.items() if p in w.index and u in w.users}
    ranked = rank_all(w, tg)
    return {m: score_lists(w, ranked[m], tg) for m in ("random", "popularity (global)", "blend")}


def top_rules(w: recs.World, n: int = 10) -> list[dict]:
    return [
        {
            "if_saved": [w.titles[i] for i in sorted(r.antecedent)],
            "then": w.titles[r.consequent],
            "support": round(r.support, 4),
            "confidence": round(r.confidence, 3),
            "lift": round(r.lift, 2),
        }
        for r in w.rules[:n]
    ]


def run(db: Session, store: Store) -> dict:
    saves = recs.load_saves(db, synthetic_only=True)  # dev-account saves would shift the numbers
    end = max(s.ts for s in saves)
    test_cut, val_cut = end - HOLDOUT, end - 2 * HOLDOUT

    wv = recs.build(db, [s for s in saves if s.ts < val_cut], val_cut)
    tv = targets(wv, saves, val_cut, test_cut)
    tuned, tuned_v, top_grid = tune(wv, tv)

    wt = recs.build(db, [s for s in saves if s.ts < test_cut], test_cut)
    tt = targets(wt, saves, test_cut, end + timedelta(seconds=1))
    ranked = rank_all(wt, tt)
    test = {m: score_lists(wt, r, tt) for m, r in ranked.items()}
    cold = cold_start(wt, tt)
    loo = leave_one_out(db, saves)
    _figure(test, cold)

    table = [{"method": m, **{k: v for k, v in s.items() if k != "users"}} for m, s in test.items()]
    table += [
        {"method": f"{r['method']} @ {r['saves']} saves", "Hit@10": r["Hit@10"],
         "nDCG@10": r["nDCG@10"], "coverage": None, "ILD": None}
        for r in cold
    ]  # fmt: skip
    table += [
        {"method": f"leave-one-out: {m}", "Hit@10": s["Hit@10"], "nDCG@10": s["nDCG@10"],
         "coverage": s["coverage"], "ILD": s["ILD"]}
        for m, s in loo.items()
    ]  # fmt: skip
    result = {
        "split": {
            "validation_cut": val_cut,
            "test_cut": test_cut,
            "end": end,
            "validation_users": len(tv),
            "test_users": len(tt),
            "test_saves": sum(len(x) for x in tt.values()),
        },  # fmt: skip
        "weights": {
            "cold": recs.COLD,
            "warm_production": recs.WARM,
            "warm_tuned": tuned,
            "validation_nDCG@10": tuned_v,
            "grid_top10": top_grid,
            "production_matches_tuned": tuned == recs.WARM,
        },  # fmt: skip
        "test": test,
        "cold_start": cold,
        "leave_one_out": loo,
        "rules": {"itemsets": wt.itemsets, "rules": len(wt.rules), "top": top_rules(wt)},
    }
    return write(db, "recs", result, table)


def _figure(test: dict, cold: list[dict]) -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    names = list(test)
    a.barh(names, [test[m]["nDCG@10"] for m in names], color="#555")
    a.invert_yaxis()
    a.set_xlabel("nDCG@10 (test, last 4 weeks)")
    for m, style in (("blend", "-o"), ("popularity (global)", "--s")):
        rows = [r for r in cold if r["method"] == m]
        b.plot([r["saves"] for r in rows], [r["Hit@10"] for r in rows], style, label=m)
    b.set_xticks(COLD_KS)
    b.set_xlabel("saves in history")
    b.set_ylabel("Hit@10")
    b.set_title("Cold start")
    b.legend()
    fig.tight_layout()
    fig.savefig(results_dir() / "figures" / "recs.png", dpi=130)
    plt.close(fig)
