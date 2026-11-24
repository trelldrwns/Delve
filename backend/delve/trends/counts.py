"""Daily per-topic activity from the event stream (MAIN_PROMPT §8.6), on IST calendar days.

Signals, each attributed to every topic of its item:
  posts     posts tagged with the topic (hidden posts left out)
  saves     saves of papers in the topic (`paper_topics`)
  searches  searches whose query embedding is nearest the topic (cosine >= SEARCH_MIN)
  views     paper views and search clicks on the topic's papers

`views` is not in the spec's list. The three listed signals average under one count per
topic-day on the synthetic university, and the planted `observed_ratio` in
`ground_truth/spikes.csv` measures views and clicks too, so they are counted as well.

members   distinct members active in the topic that day (any signal). Spike detection and
          trending use this, not raw counts: one session emits several same-topic events
          (search, click, view, save), so raw counts are clumpy, and one account alone can't
          fake a spike. On the synthetic university it cut z-score false alarms 4x at the same
          recall (see `eval/results/spikes.json`).
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from delve.db.models import Topic, TopicDaily
from delve.text import embeddings

SIGNALS = ("posts", "saves", "searches", "views")
SEARCH_MIN = 0.3  # a query this far from every topic name counts for none

_PAPER_EVENTS = """
select pt.topic_id, (e.ts at time zone 'Asia/Kolkata')::date, e.user_id,
       case when e.type = 'save' then 'saves' else 'views' end
from events e join paper_topics pt on pt.paper_id = e.entity_id
where e.type in ('save', 'view_paper', 'search_click') {synth}
"""
_POSTS = """
select pt.topic_id, (p.created_at at time zone 'Asia/Kolkata')::date, p.author_id, 'posts'
from posts p join post_topics pt on pt.post_id = p.id
where not p.is_hidden {synth}
"""
_SEARCHES = """
select lower(trim(query)), (ts at time zone 'Asia/Kolkata')::date, user_id
from events where type = 'search' and coalesce(trim(query), '') <> '' {synth}
"""


@dataclass
class Daily:
    topics: list[uuid.UUID]
    days: list[date]
    counts: dict[str, np.ndarray]  # signal -> (topics, days) int array
    members: np.ndarray  # (topics, days) distinct members

    @property
    def total(self) -> np.ndarray:
        return sum(self.counts.values())


def query_topics(db: Session, queries: list[str]) -> dict[str, uuid.UUID]:
    """Nearest topic per search query by embedding cosine; far-off queries are dropped."""
    if not queries:
        return {}
    topics = db.execute(
        select(Topic.id, Topic.embedding).where(Topic.embedding.is_not(None)).order_by(Topic.id)
    ).all()
    if not topics:
        return {}
    t = np.array([e for _, e in topics], dtype=np.float32)
    q = np.array(embeddings.embed(queries), dtype=np.float32)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    sims = q @ t.T
    best = sims.argmax(axis=1)
    return {
        qs: topics[j].id for qs, j, s in zip(queries, best, sims.max(axis=1), strict=True)
        if s >= SEARCH_MIN
    }  # fmt: skip


def attributed(db: Session, synthetic_only: bool = False) -> list[tuple]:
    """The topic-attributed event stream: (topic_id, day, user_id, signal), one row per
    item-topic pair. Daily counts and the stream sketches both read this."""
    rows = []
    for sql, alias in ((_PAPER_EVENTS, "e."), (_POSTS, "p.")):
        synth = f"and {alias}is_synthetic" if synthetic_only else ""
        rows += db.execute(text(sql.format(synth=synth))).all()
    searches = db.execute(
        text(_SEARCHES.format(synth="and is_synthetic" if synthetic_only else ""))
    ).all()
    nearest = query_topics(db, sorted({q for q, _, _ in searches}))
    rows += [(nearest[q], d, u, "searches") for q, d, u in searches if q in nearest]
    return rows


def daily(db: Session, synthetic_only: bool = False, rows: list[tuple] | None = None) -> Daily:
    rows = attributed(db, synthetic_only) if rows is None else rows
    topics = list(db.scalars(select(Topic.id).order_by(Topic.id)))
    if not rows:
        empty = np.zeros((len(topics), 0), dtype=np.int64)
        return Daily(topics, [], {s: empty for s in SIGNALS}, empty)
    first, last = min(r[1] for r in rows), max(r[1] for r in rows)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    ti = {t: i for i, t in enumerate(topics)}
    counts = {s: np.zeros((len(topics), len(days)), dtype=np.int64) for s in SIGNALS}
    members = np.zeros((len(topics), len(days)), dtype=np.int64)
    for topic, d, _, signal in rows:
        counts[signal][ti[topic], (d - first).days] += 1
    for topic, d, _ in {(t, d, u) for t, d, u, _ in rows if u is not None}:
        members[ti[topic], (d - first).days] += 1
    return Daily(topics, days, counts, members)


def write(db: Session, dl: Daily) -> int:
    """Replace `topic_daily` with these counts (non-zero topic-days only)."""
    db.execute(delete(TopicDaily))
    total = dl.total
    rows = [
        {"topic_id": t, "day": d, **{s: int(dl.counts[s][i, j]) for s in SIGNALS},
         "total": int(total[i, j]), "members": int(dl.members[i, j])}
        for i, t in enumerate(dl.topics) for j, d in enumerate(dl.days) if total[i, j]
    ]  # fmt: skip
    for k in range(0, len(rows), 5000):
        db.execute(TopicDaily.__table__.insert(), rows[k : k + 5000])
    return len(rows)
