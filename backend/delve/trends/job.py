"""Nightly trends job (`make jobs JOBS=trends`): rebuild `topic_daily`, detect spikes over the
whole history, upsert `trend_alerts`, notify followers of a topic about a fresh spike. Also the
online trending read used by the topics API.

Alerts are recomputed every night and upserted on (topic, day, method), so an admin's
acknowledged / dismissed status survives. Open alerts that no longer fire are removed.
Only z-score and EWMA alerts are stored; the fixed threshold is an evaluation baseline.
"""

import logging
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import FollowTopic, Notification, TopicDaily, TrendAlert
from delve.trends import counts, detect

log = logging.getLogger("delve.trends")
IST = ZoneInfo("Asia/Kolkata")
STORED = ("zscore", "ewma")
NOTIFY_METHOD = "zscore"  # the spec's alert rule; EWMA is the comparison
NOTIFY_DAYS = 2  # only alerts this recent notify, so a rebuild over history never does


def ist_today() -> date:
    return datetime.now(IST).date()


def day_start(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=IST)


def run(db: Session, store=None) -> dict:
    dl = counts.daily(db)
    topic_days = counts.write(db, dl)
    alerts = detect.detect(dl.members, STORED)
    rows = [
        {"topic_id": dl.topics[a.topic], "day": day_start(dl.days[a.day]), "count": a.count,
         "baseline_mean": _f(a.mean), "baseline_std": _f(a.std), "z": _f(a.z), "method": a.method}
        for a in alerts
    ]  # fmt: skip
    keys = {(r["topic_id"], r["day"], r["method"]) for r in rows}
    before = set(db.execute(select(TrendAlert.topic_id, TrendAlert.day, TrendAlert.method)).all())
    stale = [k for k in before if k not in keys]
    if stale:
        db.execute(
            delete(TrendAlert).where(
                TrendAlert.status == "open",
                tuple_(TrendAlert.topic_id, TrendAlert.day, TrendAlert.method).in_(stale),
            )
        )
    for k in range(0, len(rows), 2000):
        stmt = insert(TrendAlert).values(rows[k : k + 2000])
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["topic_id", "day", "method"],
                set_={c: stmt.excluded[c] for c in ("count", "baseline_mean", "baseline_std", "z")}
                | {"updated_at": func.now()},
            )
        )
    recent = day_start(ist_today() - timedelta(days=NOTIFY_DAYS))
    fresh = sorted({
        r["topic_id"] for r in rows
        if r["method"] == NOTIFY_METHOD and r["day"] >= recent
        and (r["topic_id"], r["day"], r["method"]) not in before
    })  # fmt: skip
    notified = notify_followers(db, fresh)
    db.commit()
    out = {"topic_days": topic_days, "alerts": len(rows), "new": len(keys - before),
           "notified": notified, "days": len(dl.days)}  # fmt: skip
    log.info("trends", extra=out)
    return out


def notify_followers(db: Session, topic_ids: list[uuid.UUID]) -> int:
    if not topic_ids:
        return 0
    followers = db.execute(
        select(FollowTopic.user_id, FollowTopic.topic_id).where(FollowTopic.topic_id.in_(topic_ids))
    ).all()
    db.add_all(
        Notification(user_id=u, type="trend", entity_type="topic", entity_id=t)
        for u, t in followers
    )
    return len(followers)


def _f(x) -> float | None:
    return None if x is None else round(float(x), 4)


# ---------- online read ----------


def current_trending(db: Session) -> dict[uuid.UUID, float]:
    """{topic_id: score} for topics trending now (score >= TREND_MIN), as of the anchor day."""
    _, scores = trend_scores(db)
    return {t: s for t, s in scores.items() if s >= detect.TREND_MIN}


def trend_scores(db: Session) -> tuple[date | None, dict[uuid.UUID, float]]:
    """(anchor day, {topic_id: score}) for every topic active in the window, trending or not."""
    totals = dict(
        db.execute(
            select(TopicDaily.day, func.sum(TopicDaily.members)).group_by(TopicDaily.day)
        ).all()
    )
    anchor = detect.anchor_day(totals)
    if anchor is None:
        return None, {}
    span = detect.TREND_DAYS + detect.BASE_DAYS
    first = anchor - timedelta(days=span - 1)
    rows = db.execute(
        select(TopicDaily.topic_id, TopicDaily.day, TopicDaily.members).where(
            TopicDaily.day >= first, TopicDaily.day <= anchor
        )
    ).all()
    topics = sorted({t for t, _, _ in rows})
    ti = {t: i for i, t in enumerate(topics)}
    m = np.zeros((len(topics), span))
    for t, d, n in rows:
        m[ti[t], (d - first).days] = n
    score, _ = detect.trending(m, span - 1)
    return anchor, {t: round(float(score[i]), 2) for t, i in ti.items()}
