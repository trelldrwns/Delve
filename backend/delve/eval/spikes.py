"""Spike detection and stream sketches (MAIN_PROMPT §9) against `ground_truth/spikes.csv`.

Synthetic activity only, so real clicks on the dev database can't move the numbers.

Detection  each method's alert days are merged into episodes (`detect.episodes`). An episode
           is a hit when it overlaps a planted window [start, start + duration + GRACE) on the
           same topic. precision = hit episodes / episodes; recall = planted spikes hit; delay
           = first alert day - start; false alarms per month = missed episodes / monitored
           months (days after the first MIN_HISTORY, which have no baseline).
           Production signal = distinct members per topic-day; raw event counts are the
           ablation. Floor sweep = sensitivity only (production FLOOR fixed beforehand).
Sketches   the topic-attributed event stream, keyed by (topic, day): Count-Min error vs
           exact counts at several widths (overall, and on the top 1% of keys: most keys hold
           a handful of events, far below the eps*N bound); HyperLogLog distinct members per
           topic vs exact.
"""

import csv
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.core.settings import get_settings  # noqa: E402
from delve.db.models import Topic  # noqa: E402
from delve.eval.common import mean, results_dir, write  # noqa: E402
from delve.ingest.bronze import Store  # noqa: E402
from delve.trends import counts, detect, sketches  # noqa: E402

GRACE = 2  # EWMA lags; an alert up to 2 days after the window still counts as that spike
CMS_WIDTHS = (28, 136, 272, 1088, 2176, 4352)  # eps = e/w ~ 0.1 ... 0.0006
CMS_DEPTH = 5  # delta = e^-5 ~ 0.7%
HLL_P = (6, 8, 10, 12)  # p=4: datasketch divides by zero once all 16 registers fill


def run(db: Session, store: Store) -> dict:
    planted = list(csv.DictReader((Path(get_settings().ground_truth_dir) / "spikes.csv").open()))
    rows = counts.attributed(db, synthetic_only=True)
    dl = counts.daily(db, rows=rows)
    slug = dict(db.execute(select(Topic.id, Topic.slug)).all())
    ti = {slug[t]: i for i, t in enumerate(dl.topics)}
    spikes = [
        {"topic": s["topic"], "row": ti[s["topic"]], "shape": s["shape"],
         "start": (date.fromisoformat(s["start_day"]) - dl.days[0]).days,
         "days": int(s["duration_days"])}
        for s in planted
    ]  # fmt: skip
    months = (len(dl.days) - detect.MIN_HISTORY) / 30.44

    def evaluate(series: np.ndarray, method: str) -> dict:
        eps = detect.episodes(detect.detect(series, (method,)))
        first: dict = {}
        hits = 0
        for e in eps:
            hit = False
            for k, s in enumerate(spikes):
                lo, hi = s["start"], s["start"] + s["days"] + GRACE
                if e["topic"] == s["row"] and e["start"] < hi and e["end"] >= lo:
                    hit = True
                    first[k] = min(first.get(k, 10**6), max(e["start"], lo))
            hits += hit
        delays = [first[k] - spikes[k]["start"] for k in sorted(first)]
        return {
            "episodes": len(eps), "hit_episodes": hits,
            "precision": hits / len(eps) if eps else 0.0, "recall": len(first) / len(spikes),
            "delay_days": mean(delays), "false_alarms_per_month": (len(eps) - hits) / months,
            "delay_per_spike": {s["topic"]: first[k] - s["start"] if k in first else None
                                for k, s in enumerate(spikes)},
        }  # fmt: skip

    results = {m: evaluate(dl.members, m) for m in detect.METHODS}
    raw = {m: evaluate(dl.total, m) for m in detect.METHODS}
    sweep, floor = {}, detect.FLOOR
    try:
        for f in (3, 4, 5, 6, 7):
            detect.FLOOR = f
            sweep[f] = {m: evaluate(dl.members, m) for m in ("zscore", "ewma")}
    finally:
        detect.FLOOR = floor

    names = {"fixed": "Fixed threshold (baseline)", "zscore": "z-score (production)",
             "ewma": "EWMA control chart"}  # fmt: skip

    def row(label: str, m: dict) -> dict:
        return {"method": label, "precision": round(m["precision"], 3),
                "recall": round(m["recall"], 3), "delay_days": round(m["delay_days"], 2),
                "false_alarms_per_month": round(m["false_alarms_per_month"], 2),
                "episodes": m["episodes"]}  # fmt: skip

    table = [row(names[m], results[m]) for m in detect.METHODS]
    table += [row(f"{names[m].split(' (')[0]} on raw event counts", raw[m]) for m in detect.METHODS]
    _figure(dl, spikes, slug)
    out = write(
        db,
        "spikes",
        {
            "planted": planted,
            "params": {
                "floor": detect.FLOOR,
                "z": detect.Z,
                "lambda": detect.LAMBDA,
                "L": detect.L,
                "baseline_days": detect.BASE_DAYS,
                "fixed_quantile": detect.FIXED_Q,
                "grace_days": GRACE,
            },  # fmt: skip
            "days": [dl.days[0], dl.days[-1]],
            "members": results,
            "raw_counts": raw,
            "floor_sweep": sweep,
        },
        table,
    )
    _sketches(db, rows)
    return out


def _sketches(db: Session, rows: list[tuple]) -> dict:
    table, cms = [], {}
    by_day = [f"{t}|{d}" for t, d, _, _ in rows]
    by_topic = [str(t) for t, _, _, _ in rows]
    runs = [(by_day, w, "topic-day") for w in CMS_WIDTHS] + [(by_topic, 272, "topic")]
    for keys, w, scope in runs:
        exact = Counter(keys)
        exact_bytes = sys.getsizeof(exact) + sum(sys.getsizeof(k) + 28 for k in exact)
        s = sketches.CountMinSketch(w, CMS_DEPTH)
        for k in keys:
            s.add(k)
        true = np.array(list(exact.values()))
        err = np.array([s.estimate(k) for k in exact]) - true
        rel = err / true
        heavy = true >= np.quantile(true, 0.99)  # CMS is built for heavy hitters
        m = {"eps": s.eps, "bound": s.eps * s.total, "keys": len(exact),
             "mean_abs_error": float(err.mean()), "mean_rel_error": float(rel.mean()),
             "top1pct_rel_error": float(rel[heavy].mean()), "max_error": int(err.max()),
             "within_bound": float((err <= s.eps * s.total).mean()), "bytes": s.nbytes,
             "exact_bytes": exact_bytes}  # fmt: skip
        cms[f"{scope}:{w}"] = m
        table.append({"sketch": f"Count-Min {CMS_DEPTH}x{w} per {scope} (ε={s.eps:.4f})",
                      "keys": m["keys"], "mean_abs_error": round(m["mean_abs_error"], 2),
                      "mean_rel_error": round(m["mean_rel_error"], 3),
                      "top1pct_rel_error": round(m["top1pct_rel_error"], 3),
                      "within_eps_N": round(m["within_bound"], 3), "bytes": s.nbytes,
                      "exact_bytes": exact_bytes})  # fmt: skip
    users: dict = defaultdict(set)
    for t, _, u, _ in rows:
        if u is not None:
            users[t].add(str(u))
    hll = {}
    for p in HLL_P:
        rel = []
        for us in users.values():
            h = sketches.hll(p)
            for u in us:
                h.update(u.encode())
            rel.append(abs(h.count() - len(us)) / len(us))
        nbytes = 2**p
        hll[p] = {"mean_rel_error": mean(rel), "max_rel_error": max(rel), "bytes": nbytes}
        exact_u = sum(sys.getsizeof(u) for us in users.values() for u in us)
        table.append({"sketch": f"HyperLogLog p={p} (distinct members per topic)",
                      "keys": len(users), "mean_abs_error": None,
                      "mean_rel_error": round(mean(rel), 3), "top1pct_rel_error": None,
                      "within_eps_N": None,
                      "bytes": nbytes * len(users), "exact_bytes": exact_u})  # fmt: skip
    return write(db, "sketches", {"stream_events": len(rows), "count_min": cms, "hll": hll}, table)


def _figure(dl: counts.Daily, spikes: list[dict], slug: dict) -> None:
    fig, axes = plt.subplots(len(spikes), 1, figsize=(9, 1.7 * len(spikes)), sharex=True)
    alerts = {m: detect.detect(dl.members, (m,)) for m in ("zscore", "ewma")}
    x = np.arange(len(dl.days))
    for ax, s in zip(np.atleast_1d(axes), spikes, strict=True):
        y = dl.members[s["row"]]
        ax.plot(x, y, color="#6b6b6b", lw=0.9)
        ax.axvspan(s["start"], s["start"] + s["days"], color="#AC8500", alpha=0.15, lw=0)
        for m, marker, color in (("zscore", "v", "#AC8500"), ("ewma", "o", "#1f1f1f")):
            ds = [a.day for a in alerts[m] if a.topic == s["row"]]
            ax.scatter(ds, y[ds] + (1.5 if m == "zscore" else 0), marker=marker, s=14, color=color,
                       label=m, zorder=3)  # fmt: skip
        ax.set_ylabel(s["topic"], rotation=0, ha="right", fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
    ticks = [i for i, d in enumerate(dl.days) if d.day == 1]
    axes[-1].set_xticks(ticks, [dl.days[i].strftime("%b") for i in ticks])
    axes[0].legend(loc="upper left", fontsize=7, frameon=False)
    fig.suptitle("Members per topic-day; planted window shaded; alerts marked", fontsize=9)
    fig.tight_layout()
    fig.savefig(results_dir() / "figures" / "spikes.png", dpi=130)
    plt.close(fig)
