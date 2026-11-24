"""Per-account spam features (MAIN_PROMPT §8.6). One row per member over their whole history;
the rate features look at rolling windows (the busiest 24 hours and 7 days), so an account
that spammed once in July still stands out in November.

group    feature           what it is
rate     items_per_day     posts + comments per day of account age (age floored at 7 days)
         peak_24h          most posts + comments inside any 24-hour window
         peak_7d           most posts + comments inside any 7-day window
         burstiness        coefficient of variation of the gaps between posts and comments
content  link_ratio        share of posts and comments that carry a URL
         dup_rate          share of posts and comments that are a near-copy of another of the
                           account's own (MinHash, the dedup shingles, Jaccard >= 0.7)
         tags_per_post     mean topics per post
social   follow_ratio      following / (followers + 1): the follower/following ratio turned so
                           that high = suspicious, like every other feature
         vote_reciprocity  share of the account's upvotes that go to members who have upvoted it
                           back at least 3 times (a vote ring); 0 under 3 upvotes
profile  account_age_days  days since sign-up
         topic_drift       share of posts in none of the member's declared topics
"""

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from delve.dedup import minhash

FEATURES = (
    ("items_per_day", "rate"), ("peak_24h", "rate"), ("peak_7d", "rate"), ("burstiness", "rate"),
    ("link_ratio", "content"), ("dup_rate", "content"), ("tags_per_post", "content"),
    ("follow_ratio", "social"), ("vote_reciprocity", "social"),
    ("account_age_days", "profile"), ("topic_drift", "profile"),
)  # fmt: skip
NAMES = tuple(n for n, _ in FEATURES)
GROUPS = tuple(dict.fromkeys(g for _, g in FEATURES))
URL = re.compile(r"https?://|www\.", re.I)
DUP_J = 0.7
ACTIVE_MIN = 3
RECIPROCAL = 3  # upvotes back that make a vote "returned": a habit, not a coincidence


@dataclass
class Table:
    users: list[uuid.UUID]
    handles: list[str]
    X: np.ndarray  # (users, features) raw values, columns in NAMES order
    items: np.ndarray  # posts + comments per user (rules need volume)
    votes: np.ndarray  # upvotes cast per user

    @property
    def active(self) -> np.ndarray:
        """Accounts that wrote enough to spam at all: >= 3 posts and comments. The rest
        (readers, voters, new sign-ups) are never scored: to IForest, writing nothing is
        unusual, and it ranked quiet readers next to spammers."""
        return self.items >= ACTIVE_MIN


def _rows(db: Session, sql: str, synth: str) -> list:
    return db.execute(text(sql.format(synth=synth))).all()


def compute(db: Session, now: datetime, synthetic_only: bool = False) -> Table:
    s = "and u.is_synthetic" if synthetic_only else ""
    users = _rows(db, "select u.id, u.handle, u.created_at from users u "
                      "where u.role <> 'admin' {synth} order by u.id", s)  # fmt: skip
    items: dict = defaultdict(list)  # user -> [(ts, title, body, has_link)]
    posts: dict = defaultdict(list)  # user -> [set(topic_ids)]
    for uid, ts, title, body, link, topics in _rows(db, """
        select p.author_id, p.created_at, coalesce(p.title, ''), p.body,
               exists(select 1 from post_attachments a
                      where a.post_id = p.id and a.url is not null),
               array(select topic_id from post_topics pt where pt.post_id = p.id)
        from posts p""", ""):  # fmt: skip
        items[uid].append((ts, title, body, link or bool(URL.search(body))))
        posts[uid].append(set(topics))
    for uid, ts, body in _rows(db, "select author_id, created_at, body from comments", ""):
        items[uid].append((ts, "", body, bool(URL.search(body))))
    following = dict(_rows(db, "select follower_id, count(*) from follows_user group by 1", ""))
    followers = dict(_rows(db, "select followee_id, count(*) from follows_user group by 1", ""))
    declared: dict = defaultdict(set)
    for uid, tid in _rows(db, "select user_id, topic_id from user_topics", ""):
        declared[uid].add(tid)
    upvoted: dict = defaultdict(list)  # voter -> [author of each upvoted item]
    for voter, author in _rows(db, """
        select v.user_id, coalesce(p.author_id, c.author_id) from votes v
        left join posts p on v.target_type = 'post' and p.id = v.target_id
        left join comments c on v.target_type = 'comment' and c.id = v.target_id
        where v.value > 0""", ""):  # fmt: skip
        if author is not None and author != voter:
            upvoted[voter].append(author)
    fans: dict = defaultdict(lambda: defaultdict(int))  # author -> {voter: upvotes given}
    for voter, authors in upvoted.items():
        for a in authors:
            fans[a][voter] += 1

    X = np.zeros((len(users), len(NAMES)))
    n_items = np.zeros(len(users), dtype=int)
    n_votes = np.zeros(len(users), dtype=int)
    for i, (uid, _, created) in enumerate(users):
        its = sorted(items.get(uid, []), key=lambda x: x[0])
        ts = np.array([x[0].timestamp() for x in its])
        age = max((now - created).total_seconds() / 86400, 0.0)
        ps = posts.get(uid, [])
        votes = upvoted.get(uid, [])
        X[i] = [
            len(its) / max(age, 7.0),
            _peak(ts, 86400),
            _peak(ts, 7 * 86400),
            _cv(np.diff(ts)) if len(ts) >= 3 else 0.0,
            sum(x[3] for x in its) / len(its) if its else 0.0,
            _dup_rate(its),
            np.mean([len(t) for t in ps]) if ps else 0.0,
            following.get(uid, 0) / (followers.get(uid, 0) + 1),
            sum(fans[uid][a] >= RECIPROCAL for a in votes) / len(votes) if len(votes) >= 3 else 0.0,
            age,
            sum(not (t & declared[uid]) for t in ps) / len(ps) if ps else 0.0,
        ]
        n_items[i], n_votes[i] = len(its), len(votes)
    return Table([u[0] for u in users], [u[1] for u in users], X, n_items, n_votes)


def _peak(ts: np.ndarray, window: float) -> int:
    """Most timestamps inside any window of this length (two pointers over sorted times)."""
    best, lo = 0, 0
    for hi in range(len(ts)):
        while ts[hi] - ts[lo] > window:
            lo += 1
        best = max(best, hi - lo + 1)
    return best


def _cv(gaps: np.ndarray) -> float:
    m = gaps.mean()
    return float(gaps.std() / m) if m > 0 else 0.0


def _dup_rate(its: list[tuple]) -> float:
    if len(its) < 2:
        return 0.0
    recs = [minhash.Record(id=k, title=t, abstract=b) for k, (_, t, b, _) in enumerate(its)]
    dup = {x for a, b, j in minhash.scored_pairs(recs) if j >= DUP_J for x in (a, b)}
    return len(dup) / len(its)
