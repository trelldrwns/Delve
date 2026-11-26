"""Spam scoring (MAIN_PROMPT §8.6): Isolation Forest over the account features, a rules
baseline, and plain-language reasons for the admin flag queue.

iforest  scikit-learn IsolationForest (300 trees, fixed seed) on log1p of the features; score =
         -score_samples, so higher = more anomalous (~0.35 typical, > 0.5 isolated quickly).
         No labels are used: it learns what typical active members look like.
reasons  the features where the account sits furthest above the typical member, as robust
         z = (x - median) / (1.4826 * MAD, or the std where MAD is 0); shown when z >= REASON_Z.
rules    the baseline the spec names: rate + links + duplicates, fixed thresholds.
"""

import numpy as np
from sklearn.ensemble import IsolationForest

from delve.spam.features import NAMES, Table

SEED = 42
REASON_Z, MAX_REASONS = 3.0, 3

LABELS = {
    "items_per_day": "{v:.1f} posts and comments a day (typical {m:.1f})",
    "peak_24h": "{v:.0f} posts and comments within 24 hours (typical {m:.0f})",
    "peak_7d": "{v:.0f} posts and comments within 7 days (typical {m:.0f})",
    "burstiness": "Posts in bursts: gap variation {v:.1f} (typical {m:.1f})",
    "link_ratio": "{v:.0%} of posts and comments carry links (typical {m:.0%})",
    "dup_rate": "{v:.0%} of posts and comments are near-copies of each other (typical {m:.0%})",
    "tags_per_post": "{v:.1f} topics per post (typical {m:.1f})",
    "follow_ratio": "Follows {v:.0f}× as many members as follow them (typical {m:.1f}×)",
    "vote_reciprocity": "{v:.0%} of upvotes go to members who upvote back (typical {m:.0%})",
    "account_age_days": "Account {v:.0f} days old (typical {m:.0f})",
    "topic_drift": "{v:.0%} of posts outside declared interests (typical {m:.0%})",
}

RULES = (
    ("rate", lambda f, n: f["peak_24h"] >= 10, "{peak_24h:.0f} posts and comments within 24 hours"),
    ("links", lambda f, n: n >= 5 and f["link_ratio"] >= 0.5,
     "{link_ratio:.0%} of posts and comments carry links"),
    ("duplicates", lambda f, n: n >= 3 and f["dup_rate"] >= 0.3,
     "{dup_rate:.0%} of posts and comments are near-copies of each other"),
)  # fmt: skip


def iforest(t: Table, columns: list[int] | None = None, seed: int = SEED) -> np.ndarray:
    """Score per user; inactive accounts get 0 and are left out of the fit."""
    cols = columns if columns is not None else list(range(len(NAMES)))
    act = t.active
    scores = np.zeros(len(t.users))
    if act.sum() >= 2:
        Z = np.log1p(np.maximum(t.X[act][:, cols], 0))
        scores[act] = -IsolationForest(n_estimators=300, random_state=seed).fit(Z).score_samples(Z)
    return scores


def reasons(t: Table, i: int, columns: list[int] | None = None) -> list[dict]:
    cols = columns if columns is not None else list(range(len(NAMES)))
    ref = t.X[t.active]  # "typical" = a typical active member
    med = np.median(ref, axis=0)
    mad = 1.4826 * np.median(np.abs(ref - med), axis=0)
    # most members never post a link, so MAD is often 0; fall back to the std there
    scale = np.maximum(np.where(mad > 0, mad, ref.std(axis=0)), 1e-6)
    z = (t.X[i] - med) / scale
    top = sorted((c for c in cols if z[c] >= REASON_Z), key=lambda c: -z[c])[:MAX_REASONS]
    return [
        {"feature": NAMES[c], "value": round(float(t.X[i, c]), 3),
         "typical": round(float(med[c]), 3), "z": round(float(z[c]), 1),
         "label": LABELS[NAMES[c]].format(v=t.X[i, c], m=med[c])}
        for c in top
    ]  # fmt: skip


def rules(t: Table) -> list[tuple[float, list[dict]]]:
    """(score = share of rules fired, reasons) per user."""
    out = []
    for i in range(len(t.users)):
        f = dict(zip(NAMES, t.X[i], strict=True))
        fired = [(name, msg) for name, test, msg in RULES if test(f, t.items[i])]
        out.append((len(fired) / len(RULES),
                    [{"rule": name, "label": msg.format(**f)} for name, msg in fired]))  # fmt: skip
    return out
