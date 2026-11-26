"""Paper recommendations (MAIN_PROMPT §8.5): profile vectors, five scorers, blend and reasons.

World     everything shared by all members, built from a list of saves (all of them in
          production; only those before a cut-off in the evaluation): canonical papers with
          embeddings, topics, item-item similarity, FP-Growth rules, popularity, member contexts.
Profile   weighted mean of interest-topic embeddings, the member's interest-text vector and
          recency-decayed saved-paper embeddings (half-life 30 days).
Scorers   each returns one score per paper in [0, 1]:
          content     cosine(profile, paper)
          itemitem    sum over the member's saves of cosine item-item similarity (save matrix)
          rules       best FP-Growth confidence among rules whose antecedent the member saved
          social      followed members who saved the paper (3 or more = 1)
          popularity  decayed save count + PageRank, x1 in the member's topics, x0.25 elsewhere
Blend     sum of weight x score. With fewer than COLD_SAVES saves the weights slide from COLD
          (topic popularity and content) to WARM (tuned on the validation split), so personal
          signals take over as history grows. The largest weighted term is the shown reason.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from scipy import sparse
from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.db.models import (
    EMBED_DIM,
    FollowTopic,
    FollowUser,
    Paper,
    PaperTopic,
    Save,
    Topic,
    User,
    UserTopic,
)
from delve.recs import rules as rules_mod

COMPONENTS = ("content", "itemitem", "rules", "social", "popularity")
HALF_LIFE_DAYS = 30.0
COLD_SAVES = 3
OFF_TOPIC = 0.25  # popularity factor for papers outside the member's topics
COLD = {"content": 0.4, "itemitem": 0.0, "rules": 0.0, "social": 0.0, "popularity": 0.6}
# Chosen on the validation split by `python -m delve.eval recs` (eval/results/recs.json)
WARM = {"content": 1.0, "itemitem": 0.0, "rules": 0.5, "social": 0.5, "popularity": 2.0}


@dataclass(frozen=True)
class SaveRow:
    user_id: uuid.UUID
    paper_id: uuid.UUID
    collection_id: uuid.UUID | None
    ts: datetime


@dataclass
class UserCtx:
    id: uuid.UUID
    school_id: uuid.UUID | None
    topics: set[uuid.UUID]  # declared (user_topics) and followed topics
    interest: np.ndarray | None
    follows: set[uuid.UUID]
    saves: list[tuple[int, datetime]] = field(default_factory=list)  # (paper index, saved at)


@dataclass
class World:
    now: datetime
    ids: list[uuid.UUID]
    index: dict[uuid.UUID, int]
    titles: list[str]
    emb: np.ndarray  # (n, d), unit rows
    paper_topics: list[set[uuid.UUID]]
    topic_names: dict[uuid.UUID, str]
    topic_emb: dict[uuid.UUID, np.ndarray]
    school_topics: dict[uuid.UUID, set[uuid.UUID]]
    pop: np.ndarray  # global popularity in [0, 1]
    ii_items: np.ndarray  # paper indexes that have saves
    ii_col: dict[int, int]  # paper index -> row/column of ii_sim
    ii_sim: np.ndarray  # cosine item-item similarity among ii_items, zero diagonal
    rules: list[rules_mod.Rule]
    rules_by_item: dict[int, list[rules_mod.Rule]]
    itemsets: int
    users: dict[uuid.UUID, UserCtx]


@dataclass
class Rec:
    id: uuid.UUID
    score: float
    reason: str
    method: str


# ---------- building ----------


def load_saves(db: Session, synthetic_only: bool = False) -> list[SaveRow]:
    q = select(Save.user_id, Save.paper_id, Save.collection_id, Save.created_at)
    if synthetic_only:
        q = q.where(Save.is_synthetic)
    rows = db.execute(q.order_by(Save.created_at, Save.id)).all()
    return [SaveRow(*r) for r in rows]


def decay(age_days: float) -> float:
    return 0.5 ** (max(0.0, age_days) / HALF_LIFE_DAYS)


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def build(db: Session, saves: list[SaveRow], now: datetime) -> World:
    rows = db.execute(
        select(Paper.id, Paper.title, Paper.embedding, Paper.pagerank)
        .where(Paper.canonical, Paper.embedding.is_not(None))
        .order_by(Paper.id)
    ).all()
    ids = [r[0] for r in rows]
    index = {p: i for i, p in enumerate(ids)}
    emb = np.array([r[2] for r in rows], dtype=np.float32).reshape(len(rows), EMBED_DIM)
    emb /= np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-9)
    pagerank = np.array([r[3] or 0.0 for r in rows], dtype=np.float32)

    paper_topics: list[set[uuid.UUID]] = [set() for _ in ids]
    for pid, tid in db.execute(select(PaperTopic.paper_id, PaperTopic.topic_id)):
        if (i := index.get(pid)) is not None:
            paper_topics[i].add(tid)
    topic_names, topic_emb, school_topics = {}, {}, defaultdict(set)
    for tid, name, sid, e in db.execute(
        select(Topic.id, Topic.name, Topic.school_id, Topic.embedding)
    ):
        topic_names[tid] = name
        if e is not None:
            topic_emb[tid] = _unit(np.asarray(e, dtype=np.float32))
        if sid:
            school_topics[sid].add(tid)

    users = _users(db)
    saves = [s for s in saves if s.paper_id in index]
    by_user: dict[uuid.UUID, dict[int, datetime]] = defaultdict(dict)
    by_coll: dict[uuid.UUID, set[int]] = defaultdict(set)
    for s in saves:
        i = index[s.paper_id]
        by_user[s.user_id].setdefault(i, s.ts)  # first save of the paper counts
        if s.collection_id:
            by_coll[s.collection_id].add(i)
    for uid, items in by_user.items():
        if uid in users:
            users[uid].saves = sorted(items.items(), key=lambda x: (x[1], x[0]))

    # popularity: recency-decayed save count (log) and citation PageRank, both in [0, 1]
    hot = np.zeros(len(ids), dtype=np.float32)
    for items in by_user.values():
        for i, ts in items.items():
            hot[i] += decay((now - ts).total_seconds() / 86400)
    hot = np.log1p(hot)
    pop = 0.7 * (hot / hot.max() if hot.max() > 0 else hot) + 0.3 * pagerank

    # item-item cosine on the binary member x paper save matrix
    ii_items = np.array(sorted({i for items in by_user.values() for i in items}), dtype=np.int64)
    ii_col = {int(p): k for k, p in enumerate(ii_items)}
    members = sorted(by_user, key=str)
    r_idx = [m for m, u in enumerate(members) for _ in by_user[u]]
    c_idx = [ii_col[i] for u in members for i in by_user[u]]
    x = sparse.csr_matrix(
        (np.ones(len(r_idx), dtype=np.float32), (r_idx, c_idx)),
        shape=(len(members), len(ii_items)),
    )
    co = (x.T @ x).toarray()
    norms = np.sqrt(np.maximum(np.diag(co), 1e-9))
    ii_sim = (co / np.outer(norms, norms)).astype(np.float32)
    np.fill_diagonal(ii_sim, 0.0)

    baskets = [set(items) for items in by_user.values()] + list(by_coll.values())
    rules, itemsets = rules_mod.mine(baskets)
    return World(
        now=now, ids=ids, index=index, titles=[r[1] for r in rows], emb=emb,
        paper_topics=paper_topics, topic_names=topic_names, topic_emb=topic_emb,
        school_topics=dict(school_topics), pop=pop.astype(np.float32), ii_items=ii_items,
        ii_col=ii_col, ii_sim=ii_sim, rules=rules, rules_by_item=rules_mod.by_item(rules),
        itemsets=itemsets, users=users,
    )  # fmt: skip


def _users(db: Session, only: uuid.UUID | None = None) -> dict[uuid.UUID, UserCtx]:
    def where(col):
        return [col == only] if only else []

    out = {
        uid: UserCtx(
            uid, sid, set(), None if e is None else _unit(np.asarray(e, np.float32)), set()
        )
        for uid, sid, e in db.execute(
            select(User.id, User.school_id, User.interest_embedding).where(*where(User.id))
        )
    }
    for uid, tid in db.execute(
        select(UserTopic.user_id, UserTopic.topic_id).where(*where(UserTopic.user_id))
    ):
        if uid in out:
            out[uid].topics.add(tid)
    for uid, tid in db.execute(
        select(FollowTopic.user_id, FollowTopic.topic_id).where(*where(FollowTopic.user_id))
    ):
        if uid in out:
            out[uid].topics.add(tid)
    follows = select(FollowUser.follower_id, FollowUser.followee_id)
    for a, b in db.execute(follows.where(*where(FollowUser.follower_id))):
        if a in out:
            out[a].follows.add(b)
    return out


def fresh_user(db: Session, w: World, user_id: uuid.UUID) -> UserCtx:
    """A member's context read now from the database (fresh saves, topics, follows), for the
    API: the cached World may be minutes old, a member's own actions must count at once."""
    u = _users(db, user_id).get(user_id) or UserCtx(user_id, None, set(), None, set())
    rows = db.execute(
        select(Save.paper_id, Save.created_at)
        .where(Save.user_id == user_id)
        .order_by(Save.created_at, Save.id)
    ).all()
    first: dict[int, datetime] = {}
    for pid, ts in rows:
        if (i := w.index.get(pid)) is not None:
            first.setdefault(i, ts)
    u.saves = sorted(first.items(), key=lambda x: (x[1], x[0]))
    return u


# ---------- scoring ----------


def user_topics(w: World, u: UserCtx) -> set[uuid.UUID]:
    """Declared and followed topics; a member with none falls back to their school's topics."""
    return u.topics or (w.school_topics.get(u.school_id, set()) if u.school_id else set())


def profile(w: World, u: UserCtx) -> np.ndarray | None:
    parts: list[tuple[float, np.ndarray]] = []
    tv = [w.topic_emb[t] for t in user_topics(w, u) if t in w.topic_emb]
    if tv:
        parts.append((1.0, _unit(np.mean(tv, axis=0))))
    if u.interest is not None:
        parts.append((1.0, u.interest))
    if u.saves:
        d = np.array([decay((w.now - ts).total_seconds() / 86400) for _, ts in u.saves])
        v = (d[:, None] * w.emb[[i for i, _ in u.saves]]).sum(axis=0) / d.sum()
        parts.append((2.0 * min(len(u.saves), 5) / 5, _unit(v)))
    if not parts:
        return None
    return _unit(sum(wt * v for wt, v in parts)).astype(np.float32)


def _scale(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, None)
    m = x.max() if len(x) else 0
    return x / m if m > 0 else x


def components(w: World, u: UserCtx) -> dict[str, np.ndarray]:
    n = len(w.ids)
    v = profile(w, u)
    content = _scale(w.emb @ v) if v is not None else np.zeros(n, np.float32)

    itemitem = np.zeros(n, np.float32)
    for i, ts in u.saves:
        if (k := w.ii_col.get(i)) is not None:
            itemitem[w.ii_items] += decay((w.now - ts).total_seconds() / 86400) * w.ii_sim[k]

    saved = {i for i, _ in u.saves}
    rules = np.zeros(n, np.float32)
    for i in saved:
        for r in w.rules_by_item.get(i, ()):
            if r.antecedent <= saved:
                rules[r.consequent] = max(rules[r.consequent], r.confidence)

    social = np.zeros(n, np.float32)
    for f in u.follows:
        if fu := w.users.get(f):
            for i, _ in fu.saves:
                social[i] += 1
    topics = user_topics(w, u)
    match = np.array([1.0 if t & topics else OFF_TOPIC for t in w.paper_topics], np.float32)
    return {
        "content": content,
        "itemitem": _scale(itemitem),
        "rules": rules,
        "social": np.minimum(social, 3) / 3,
        "popularity": _scale(w.pop * match),
    }


def weights_for(n_saves: int, warm: dict[str, float] = WARM) -> dict[str, float]:
    a = min(n_saves, COLD_SAVES) / COLD_SAVES
    return {c: (1 - a) * COLD[c] + a * warm[c] for c in COMPONENTS}


def blend(comps: dict[str, np.ndarray], wts: dict[str, float]) -> np.ndarray:
    return sum(wts[c] * comps[c] for c in COMPONENTS)


def top_k(scores: np.ndarray, exclude: set[int], k: int) -> list[int]:
    s = scores.astype(np.float64).copy()
    if exclude:
        s[list(exclude)] = -np.inf
    k = min(k, len(s))
    part = np.argpartition(-s, k - 1)[:k] if k else np.array([], dtype=np.int64)
    # deterministic order: score, then paper index
    return [int(i) for i in sorted(part, key=lambda i: (-s[i], i)) if np.isfinite(s[i])]


def recommend(w: World, u: UserCtx, k: int = 20) -> list[Rec]:
    comps = components(w, u)
    wts = weights_for(len(u.saves))
    scores = blend(comps, wts)
    out = []
    for i in top_k(scores, {i for i, _ in u.saves}, k):
        method = max(COMPONENTS, key=lambda c: (wts[c] * comps[c][i], -COMPONENTS.index(c)))
        out.append(Rec(w.ids[i], float(scores[i]), reason(w, u, i, method), method))
    return out


# ---------- reasons ----------


def _title(t: str, n: int = 70) -> str:
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def reason(w: World, u: UserCtx, i: int, method: str) -> str:
    saved = [j for j, _ in u.saves]
    topics = user_topics(w, u)
    shared = sorted(w.topic_names[t] for t in w.paper_topics[i] & topics if t in w.topic_names)
    if method == "itemitem" and saved:
        k = w.ii_col.get(i)
        best = max(
            saved,
            key=lambda j: (w.ii_sim[w.ii_col[j], k] if k is not None and j in w.ii_col else 0, j),
        )
        return f"Because you saved “{_title(w.titles[best])}”"
    if method == "rules":
        sat = [r for r in w.rules if r.consequent == i and r.antecedent <= set(saved)]
        if sat:
            j = min(sat[0].antecedent)
            return f"Often saved together with “{_title(w.titles[j])}”"
    if method == "social":
        n = sum(1 for f in u.follows if (fu := w.users.get(f)) and any(j == i for j, _ in fu.saves))
        if n:
            return f"{n} {'person' if n == 1 else 'people'} you follow saved this"
    if method == "content" and saved:
        best = max(saved, key=lambda j: (float(w.emb[j] @ w.emb[i]), j))
        return f"Similar to “{_title(w.titles[best])}” in your library"
    if method == "popularity":
        return f"Popular in {shared[0]}" if shared else "Popular at Chanakya"
    if shared:
        return f"Matches your interest in {shared[0]}"
    return "Close to your interests"


# ---------- "members who saved this also saved" ----------


def also_saved(w: World, i: int, k: int = 10) -> tuple[list[dict], str]:
    """FP-Growth rules with this paper as the whole antecedent, then item-item neighbours."""
    items: list[dict] = []
    seen = {i}
    for r in w.rules_by_item.get(i, ()):
        if r.antecedent == {i} and r.consequent not in seen:
            seen.add(r.consequent)
            items.append({"id": str(w.ids[r.consequent]), "method": "fpgrowth",
                          "support": round(r.support, 4), "confidence": round(r.confidence, 4),
                          "lift": round(r.lift, 3)})  # fmt: skip
    if (c := w.ii_col.get(i)) is not None and len(items) < k:
        sims = w.ii_sim[c]
        for j in np.argsort(-sims, kind="stable"):
            if len(items) >= k or sims[j] <= 0:
                break
            p = int(w.ii_items[j])
            if p not in seen:
                seen.add(p)
                items.append({"id": str(w.ids[p]), "method": "itemitem",
                              "similarity": round(float(sims[j]), 4)})  # fmt: skip
    items = items[:k]
    methods = {x["method"] for x in items}
    return items, "mixed" if len(methods) > 1 else next(iter(methods), "none")
