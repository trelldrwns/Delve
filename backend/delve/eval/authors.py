"""Author entity-resolution evaluation (MAIN_PROMPT §8.3 step 7) against
`ground_truth/author_variants.csv`.

Mentions with a known identity: every OpenAlex mention (its author ID) and every planted mention
(the CSV). The planted people are split 50/50 by true author (seed 42); the logistic regression
is trained on candidate pairs of the train half, and every method is scored on the test half.

Pairs     each planted mention against every mention of known identity in its block or of its
          true author (so a variant outside the block counts as a miss)
Metric    pairwise precision / recall / F1 of "same cluster" against "same person", after
          clustering the whole corpus with that method; homonym-trap accuracy = traps kept apart
          from the real author they share a name with
Methods   exact normalised name (baseline) · threshold rule (production) · logistic regression
"""

import csv
import random
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.dedup import authors as er
from delve.eval.common import SEED, prf, write
from delve.ingest.bronze import Store


def run(db: Session, store: Store) -> dict:
    gt = list(
        csv.DictReader((Path(get_settings().ground_truth_dir) / "author_variants.csv").open())
    )
    ms = er.build_mentions(db, store)
    vecs = er.paper_vectors(db, ms)
    idx = {(m.source, m.source_id, m.position): i for i, m in enumerate(ms)}
    truth: dict[int, str] = {
        i: m.hard for i, m in enumerate(ms) if m.hard and m.source == "openalex"
    }
    planted, traps = {}, {}
    for g in gt:
        i = idx.get(("user", g["source_id"], int(g["position"])))
        if i is None:
            continue
        truth[i] = g["true_author_id"]
        planted[i] = g["true_author_id"]
        if g["variant_type"] == "homonym":
            traps[i] = g["not_author_id"]

    people = sorted(set(planted.values()))
    random.Random(SEED).shuffle(people)
    train_people = set(people[: len(people) // 2])
    split = {i: ("train" if a in train_people else "test") for i, a in planted.items()}

    blocks: dict = {}
    for i, m in enumerate(ms):
        blocks.setdefault(m.name.block, []).append(i)
    by_truth: dict = {}
    for i, t in truth.items():
        by_truth.setdefault(t, []).append(i)

    def eval_pairs(which: str) -> list[tuple[int, int]]:
        pairs = set()
        for i in planted:
            if split[i] != which:
                continue
            others = [j for j in blocks[ms[i].name.block] if j in truth] + by_truth[planted[i]]
            pairs.update(tuple(sorted((i, j))) for j in others if j != i)
        return sorted(pairs)

    # logistic regression on the train half's candidate pairs
    xs, ys = [], []
    for a, b in er.candidate_pairs(ms):
        if a in truth and b in truth and (split.get(a) == "train" or split.get(b) == "train"):
            xs.append(er.vector(er.features(ms[a], ms[b], vecs)))
            ys.append(int(truth[a] == truth[b]))
    model = LogisticRegression(class_weight="balanced", random_state=SEED, max_iter=1000)
    model.fit(xs, ys)

    def logreg(f: dict) -> float:
        return float(model.predict_proba([er.vector(f)])[0][1])

    methods = {"Exact normalised name (baseline)": er.exact_name, "Threshold rule (production)":
               er.rule, "Logistic regression": logreg}  # fmt: skip
    test_pairs = eval_pairs("test")
    table, details = [], {}
    for name, decide in methods.items():
        labels = er.cluster(ms, vecs, decide)
        tp = fp = fn = 0
        for a, b in test_pairs:
            same, pred = truth[a] == truth[b], labels[a] == labels[b]
            tp, fp, fn = tp + (same and pred), fp + (pred and not same), fn + (same and not pred)
        trap_ok = {
            i: all(labels[i] != labels[j] for j in by_truth.get(f"openalex:{t.split(':')[1]}", []))
            for i, t in traps.items()
        }
        test_traps = [ok for i, ok in trap_ok.items() if split[i] == "test"]
        m = prf(tp, fp, fn)
        details[name] = {
            **m,
            **{"tp": tp, "fp": fp, "fn": fn, "traps_all": sum(trap_ok.values())},
            **{"traps_test": sum(test_traps), "n_traps_test": len(test_traps)},
        }
        table.append({
            "method": name, **{k: round(v, 3) for k, v in m.items()},
            "homonym traps kept apart (test)": f"{sum(test_traps)}/{len(test_traps)}",
            "homonym traps kept apart (all)": f"{sum(trap_ok.values())}/{len(trap_ok)}",
        })  # fmt: skip
    return write(
        db,
        "authors",
        {
            "mentions": len(ms),
            "planted_mentions": len(planted),
            "train_people": len(train_people),
            "test_people": len(people) - len(train_people),
            "train_pairs": len(ys),
            "test_pairs": len(test_pairs),
            "logreg": {
                "features": list(er.FEATURES),
                "coef": model.coef_[0].round(3).tolist(),
                "intercept": round(float(model.intercept_[0]), 3),
            },  # fmt: skip
            "details": details,
        },
        table,
    )
