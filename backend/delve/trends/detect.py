"""Trending and spike detection on daily topic counts (MAIN_PROMPT §8.6). Pure NumPy: arrays are
(topics, days); every statistic for day d uses days before d only.

deseasonalise  x = count / weekday index. Index for day d = mean of the same weekday over the
               previous 8 weeks / mean of all those 56 days, from university-wide totals (one
               topic has too few counts per weekday for its own index)
z-score        rolling 28-day mean and std of x; alert when z >= 3 and the raw count >= FLOOR
EWMA           control chart on x: e = λx + (1-λ)e_prev; alert when e > μ + L·σ·√(λ/(2-λ))
               and the raw count >= FLOOR
fixed          raw count >= one university-wide threshold (99th percentile of topic-days)
trending       7-day exponentially decayed mean (half-life 2 days) / mean of the 28 days
               before that week; needs a decayed mean >= TREND_FLOOR
"""

from dataclasses import dataclass
from datetime import date

import numpy as np

FLOOR = 5  # minimum raw daily count for an alert
Z = 3.0
LAMBDA, L = 0.3, 3.0
BASE_DAYS, MIN_HISTORY = 28, 14
SD_MIN = 1.0  # a quiet topic's std can be ~0; one count must not be "3 sigma"
FIXED_Q = 0.99
HALF_LIFE, TREND_DAYS = 2.0, 7
TREND_FLOOR, TREND_MIN = 1.0, 1.5  # decayed members/day (median topic ~1.1); ratio
METHODS = ("fixed", "zscore", "ewma")


@dataclass
class Alert:
    topic: int  # row index
    day: int  # column index
    count: int
    mean: float | None
    std: float | None
    z: float | None
    method: str


def weekday_index(total: np.ndarray) -> np.ndarray:
    """(days,) university-wide daily totals -> seasonal index per day (1.0 without history)."""
    idx = np.ones(len(total))
    for d in range(len(total)):
        same = [total[d - 7 * k] for k in range(1, 9) if d - 7 * k >= 0]
        window = total[max(0, d - 56) : d]
        if len(same) >= 2 and window.mean() > 0:
            idx[d] = np.mean(same) / window.mean()
    return np.clip(idx, 0.25, 4.0)


def deseasonalise(counts: np.ndarray) -> np.ndarray:
    return counts / weekday_index(counts.sum(axis=0))


def _baseline(x: np.ndarray, d: int) -> tuple[np.ndarray, np.ndarray]:
    base = x[:, max(0, d - BASE_DAYS) : d]
    return base.mean(axis=1), np.maximum(base.std(axis=1, ddof=1), SD_MIN)


def zscore(counts: np.ndarray) -> list[Alert]:
    x, out = deseasonalise(counts), []
    for d in range(MIN_HISTORY, counts.shape[1]):
        mu, sd = _baseline(x, d)
        z = (x[:, d] - mu) / sd
        for t in np.nonzero((z >= Z) & (counts[:, d] >= FLOOR))[0]:
            out.append(Alert(int(t), d, int(counts[t, d]), mu[t], sd[t], z[t], "zscore"))
    return out


def ewma(counts: np.ndarray) -> list[Alert]:
    x, out = deseasonalise(counts), []
    e = x[:, 0].copy() if x.shape[1] else x[:, :0]
    width = np.sqrt(LAMBDA / (2 - LAMBDA))
    for d in range(1, counts.shape[1]):
        e = LAMBDA * x[:, d] + (1 - LAMBDA) * e
        if d < MIN_HISTORY:
            continue
        mu, sd = _baseline(x, d)
        z = (e - mu) / (sd * width)  # in control-limit units: alert at L
        for t in np.nonzero((z >= L) & (counts[:, d] >= FLOOR))[0]:
            out.append(Alert(int(t), d, int(counts[t, d]), mu[t], sd[t], z[t], "ewma"))
    return out


def fixed(counts: np.ndarray) -> list[Alert]:
    hist = counts[:, MIN_HISTORY:]
    if not hist.size:
        return []
    threshold = max(FLOOR, float(np.quantile(hist, FIXED_Q)))
    return [
        Alert(int(t), int(d), int(counts[t, d]), threshold, None, None, "fixed")
        for t, d in zip(*np.nonzero(counts >= threshold), strict=True)
        if d >= MIN_HISTORY
    ]


def detect(counts: np.ndarray, methods: tuple[str, ...] = METHODS) -> list[Alert]:
    fns = {"fixed": fixed, "zscore": zscore, "ewma": ewma}
    return [a for m in methods for a in fns[m](counts)]


def episodes(alerts: list[Alert], gap: int = 1) -> list[dict]:
    """Merge alert days per (method, topic) into runs; days up to `gap` apart join one run."""
    out: list[dict] = []
    for a in sorted(alerts, key=lambda a: (a.method, a.topic, a.day)):
        last = out[-1] if out else None
        if (
            last
            and (last["method"], last["topic"]) == (a.method, a.topic)
            and (a.day - last["end"] <= gap + 1)
        ):
            last["end"], last["peak"] = a.day, max(last["peak"], a.count)
        else:
            out.append({"method": a.method, "topic": a.topic, "start": a.day, "end": a.day,
                        "peak": a.count})  # fmt: skip
    return out


def trending(total: np.ndarray, anchor: int) -> tuple[np.ndarray, np.ndarray]:
    """(topics, days) totals -> (score, decayed mean) per topic as of column `anchor`.
    Score 0 where the decayed mean is under TREND_FLOOR."""
    w = 0.5 ** (np.arange(TREND_DAYS) / HALF_LIFE)  # w[0] = the anchor day
    recent = np.zeros((total.shape[0], TREND_DAYS))
    for k in range(TREND_DAYS):
        if anchor - k >= 0:
            recent[:, k] = total[:, anchor - k]
    decayed = recent @ w / w.sum()
    lo, hi = max(0, anchor - TREND_DAYS - BASE_DAYS + 1), max(0, anchor - TREND_DAYS + 1)
    base = total[:, lo:hi].mean(axis=1) if hi > lo else np.zeros(total.shape[0])
    score = decayed / np.maximum(base, 0.5)
    return np.where(decayed >= TREND_FLOOR, score, 0.0), decayed


def anchor_day(day_totals: dict[date, int]) -> date | None:
    """Latest day with at least half the median daily volume: 'now' for trending. The synthetic
    activity ends on 15-11, so a few real clicks since then must not make every topic look dead."""
    if not day_totals:
        return None
    med = float(np.median(list(day_totals.values())))
    return max(d for d, n in day_totals.items() if n >= 0.5 * med)
