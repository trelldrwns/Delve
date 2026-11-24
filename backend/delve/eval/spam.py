"""Spam evaluation (MAIN_PROMPT §9) against `ground_truth/spam_accounts.csv`. Synthetic members
only, so real dev accounts can't move the numbers.

split      accounts, 50/50 stratified by label, seeded: no account is in both halves
iforest    unsupervised (never sees a label). Its flag threshold is picked on dev (best F1)
           and P/R/F1 reported on test. ROC-AUC and PR-AUC need no threshold, so they are
           reported on test and on all members. The production threshold (0.5, set a priori)
           is reported on all members, plus precision@8 = planted accounts in the queue's top 8.
rules      fixed thresholds (rate + links + duplicates), no tuning; same splits.
ablation   drop one feature group, refit, score all members.
"""

import csv
import random
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.core.settings import get_settings  # noqa: E402
from delve.db.models import Event  # noqa: E402
from delve.eval.common import SEED, prf, results_dir, write  # noqa: E402
from delve.ingest.bronze import Store  # noqa: E402
from delve.spam import features, model  # noqa: E402
from delve.spam.job import FLAG_SCORE  # noqa: E402


def run(db: Session, store: Store) -> dict:
    truth = list(
        csv.DictReader((Path(get_settings().ground_truth_dir) / "spam_accounts.csv").open())
    )
    behaviour = {r["user_id"]: r["behaviour"] for r in truth}
    # 'now' = the last synthetic event, not the wall clock: account age must not drift daily
    now = db.scalar(select(func.max(Event.ts)).where(Event.is_synthetic))
    t = features.compute(db, now, synthetic_only=True)
    y = np.array([str(u) in behaviour for u in t.users], dtype=int)
    rng = random.Random(SEED)
    dev = np.zeros(len(y), dtype=bool)
    for label in (0, 1):
        idx = sorted(np.nonzero(y == label)[0])
        rng.shuffle(idx)
        dev[idx[: len(idx) // 2]] = True
    test = ~dev

    forest = model.iforest(t)
    rules = np.array([s for s, _ in model.rules(t)])
    cut = _best_threshold(forest[dev], y[dev])

    def metrics(scores: np.ndarray, mask: np.ndarray, threshold: float) -> dict:
        pred = scores[mask] >= threshold
        yy = y[mask]
        m = prf(int((pred & (yy == 1)).sum()), int((pred & (yy == 0)).sum()),
                int((~pred & (yy == 1)).sum()))  # fmt: skip
        return {**m, "roc_auc": float(roc_auc_score(yy, scores[mask])),
                "pr_auc": float(average_precision_score(yy, scores[mask])),
                "flagged": int(pred.sum()), "accounts": int(mask.sum()),
                "spam": int(yy.sum())}  # fmt: skip

    everyone = np.ones(len(y), dtype=bool)
    res = {
        "rules_test": metrics(rules, test, 1e-9),
        "iforest_test": metrics(forest, test, cut),
        "iforest_all_production": metrics(forest, everyone, FLAG_SCORE),
        "rules_all": metrics(rules, everyone, 1e-9),
    }
    order = np.argsort(-forest, kind="stable")
    res["iforest_all_production"]["precision_at_8"] = float(y[order[:8]].mean())
    ranks = {t.handles[i]: {"behaviour": behaviour[str(t.users[i])], "rank": r + 1,
                            "score": round(float(forest[i]), 3), "rules_fired": float(rules[i]),
                            "reasons": [x["label"] for x in model.reasons(t, i)]}
             for r, i in enumerate(order) if y[i]}  # fmt: skip

    ablation = {}
    for g in features.GROUPS:
        cols = [k for k, (_, grp) in enumerate(features.FEATURES) if grp != g]
        ablation[g] = metrics(model.iforest(t, cols), everyone, FLAG_SCORE)

    def row(name: str, split: str, m: dict) -> dict:
        return {"method": name, "split": split,
                **{k: round(m[k], 3) for k in ("precision", "recall", "f1", "roc_auc", "pr_auc")},
                "flagged": m["flagged"]}  # fmt: skip

    table = [
        row("Rules (baseline)", "test", res["rules_test"]),
        row(f"Isolation Forest (dev threshold {cut:.3f})", "test", res["iforest_test"]),
        row("Rules (baseline)", "all", res["rules_all"]),
        row(f"Isolation Forest (production ≥ {FLAG_SCORE})", "all", res["iforest_all_production"]),
    ] + [row(f"IForest without {g} features", "all", m) for g, m in ablation.items()]
    _figure(y, forest, rules)
    return write(
        db,
        "spam",
        {
            "dev_threshold": cut,
            "results": res,
            "planted_ranks": ranks,
            "ablation": ablation,
            "accounts": len(y),
            "scored": int(t.active.sum()),
            "spam": int(y.sum()),
        },  # fmt: skip
        table,
    )


def _best_threshold(scores: np.ndarray, y: np.ndarray) -> float:
    best, cut = -1.0, 0.5
    for c in sorted(set(scores.tolist()), reverse=True):
        pred = scores >= c
        f1 = prf(int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum()),
                 int((~pred & (y == 1)).sum()))["f1"]  # fmt: skip
        if f1 > best:
            best, cut = f1, c
    return float(cut)


def _figure(y: np.ndarray, forest: np.ndarray, rules: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(5, 4))
    for scores, label, color in ((forest, "Isolation Forest", "#AC8500"),
                                 (rules, "Rules", "#6b6b6b")):  # fmt: skip
        p, r, _ = precision_recall_curve(y, scores)
        ax.step(r, p, where="post", color=color,
                label=f"{label} (PR-AUC {average_precision_score(y, scores):.2f})")  # fmt: skip
    ax.set_xlabel(f"Recall ({int(y.sum())} planted spam accounts)")
    ax.set_ylabel("Precision")
    ax.set_xlim(0, 1.05)
    ax.set_ylim(0, 1.05)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(results_dir() / "figures" / "spam_pr.png", dpi=130)
    plt.close(fig)
