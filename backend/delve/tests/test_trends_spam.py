"""F7: sketches, spike detection, trending, the trends job, spam features/rules, the post-create
checks and the admin flag queue."""

import random
import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import select

from delve.core.security import hash_password
from delve.db.models import (
    Flag,
    FollowTopic,
    Notification,
    Post,
    PostTopic,
    Topic,
    TrendAlert,
    User,
)
from delve.db.session import SessionLocal
from delve.main import app
from delve.spam import features, model
from delve.spam import job as spam_job
from delve.tests.test_social import PW, member, post, topic_ids
from delve.trends import detect, sketches
from delve.trends import job as trends_job

# ---------- sketches ----------


def test_count_min_never_undercounts_and_stays_within_bound():
    rng = random.Random(0)
    stream = [f"k{int(rng.paretovariate(1.2))}" for _ in range(20_000)]
    exact = Counter(stream)
    cms = sketches.CountMinSketch.from_error(eps=0.01, delta=0.01)
    for k in stream:
        cms.add(k)
    errs = [cms.estimate(k) - n for k, n in exact.items()]
    assert min(errs) >= 0  # never under-counts
    bound = cms.eps * cms.total
    assert sum(e <= bound for e in errs) / len(errs) >= 0.99
    again = sketches.CountMinSketch.from_error(eps=0.01, delta=0.01)
    again.add("k1", exact["k1"])
    assert again.estimate("k1") == exact["k1"]  # keyed hash: same columns in every process
    assert cms.nbytes == cms.width * cms.depth * 8


def test_hyperloglog_estimate_is_close():
    h = sketches.hll(p=10)
    for i in range(5000):
        h.update(f"user-{i}".encode())
    assert abs(h.count() - 5000) / 5000 < 0.1
    assert sketches.hll_nbytes(h) == 1024


# ---------- detection ----------


def _series(days=140, topics=3, seed=0):
    rng = np.random.default_rng(seed)
    week = np.array([1.0, 1.05, 1.05, 1.0, 0.9, 0.55, 0.45])
    lam = 4 * week[np.arange(days) % 7]
    return rng.poisson(np.tile(lam, (topics, 1))).astype(np.int64)


def test_zscore_and_ewma_find_a_spike_and_ignore_weekends():
    c = _series()
    c[0, 100:102] += 15
    for method in ("zscore", "ewma"):
        eps = detect.episodes(detect.detect(c, (method,)))
        assert any(e["topic"] == 0 and e["start"] <= 101 and e["end"] >= 100 for e in eps)
        false = [e for e in eps if not (e["topic"] == 0 and e["end"] >= 100 and e["start"] <= 108)]
        assert len(false) <= 0.02 * c.size, (method, false)  # Poisson tail, not weekends
    assert all(a.count >= detect.FLOOR for a in detect.zscore(c))


def test_episodes_merge_nearby_days():
    a = [detect.Alert(0, d, 9, 1, 1, 4, "zscore") for d in (10, 11, 13, 20)]
    eps = detect.episodes(a)
    assert [(e["start"], e["end"]) for e in eps] == [(10, 13), (20, 20)]


def test_trending_needs_a_rise_and_volume():
    total = np.ones((3, 35))
    total[0, -5:] = 6  # rising, enough volume
    total[1] = 0.2
    total[1, -3:] = 0.9  # rising but under the floor
    score, _ = detect.trending(total, 34)
    assert score[0] >= detect.TREND_MIN and score[1] == 0 and score[2] < detect.TREND_MIN
    days = {date(2026, 11, d): 50 for d in range(1, 15)} | {date(2026, 11, 20): 2}
    assert detect.anchor_day(days) == date(2026, 11, 14)  # a few late clicks aren't "now"


# ---------- trends job ----------


def _users(db, n: int) -> list[uuid.UUID]:
    pw = hash_password(PW)
    users = [User(email=f"u{i}@chanakya.edu.in", password_hash=pw, name=f"U {i}", handle=f"u{i}",
                  role="student") for i in range(n)]  # fmt: skip
    db.add_all(users)
    db.flush()
    return [u.id for u in users]


def test_trends_job_alerts_and_notifies_followers_once():
    with SessionLocal() as db:
        topic = db.scalar(select(Topic).where(Topic.slug == "graph-theory"))
        uids = _users(db, 7)
        now = datetime.now(UTC)
        days = [(now - timedelta(days=k), [uids[k % 2]]) for k in range(1, 40)]  # 1 a day
        days.append((now, uids[:6]))  # 6 members today
        for ts, authors in days:
            for a in authors:
                p = Post(author_id=a, type="discussion", body="x", created_at=ts)
                db.add(p)
                db.flush()
                db.add(PostTopic(post_id=p.id, topic_id=topic.id))
        db.add(FollowTopic(user_id=uids[6], topic_id=topic.id))
        db.commit()
        out = trends_job.run(db)
        assert out["notified"] == 1
        alert = db.scalar(select(TrendAlert).where(TrendAlert.method == "zscore"))
        assert alert.topic_id == topic.id and alert.count == 6
        alert.status = "acknowledged"
        db.commit()
        trends_job.run(db)  # rerun: no second notification, status kept
        notes = db.scalars(select(Notification).where(Notification.type == "trend")).all()
        assert [n.user_id for n in notes] == [uids[6]]
        db.refresh(alert)
        assert alert.status == "acknowledged"


# ---------- spam ----------


def test_spam_features_rules_and_iforest_flag_a_link_burst():
    with SessionLocal() as db:
        uids = _users(db, 12)
        t0 = datetime.now(UTC) - timedelta(days=20)
        rng = random.Random(1)
        for i, u in enumerate(uids[1:]):  # ordinary members: a few posts over weeks
            for k in range(4):
                db.add(Post(author_id=u, type="discussion",
                            body=f"Notes {i} {k} on reading group {rng.random()}",
                            created_at=t0 + timedelta(days=4 * k + i % 3)))  # fmt: skip
        for k in range(12):  # the spammer: 12 link posts in an hour
            db.add(Post(author_id=uids[0], type="discussion",
                        body="Cheap essays here https://top-essay-help.example/deal",
                        created_at=t0 + timedelta(minutes=5 * k)))  # fmt: skip
        db.commit()
        t = features.compute(db, datetime.now(UTC))
        i = t.users.index(uids[0])
        f = dict(zip(features.NAMES, t.X[i], strict=True))
        assert f["peak_24h"] == 12 and f["link_ratio"] == 1.0 and f["dup_rate"] == 1.0
        score, why = model.rules(t)[i]
        assert score == 1.0 and {r["rule"] for r in why} == {"rate", "links", "duplicates"}
        assert int(np.argmax(model.iforest(t))) == i
        assert model.reasons(t, i)  # readable reasons for the queue
        spam_job.run(db)
        flags = db.scalars(select(Flag).where(Flag.entity_id == uids[0])).all()
        assert {f.model for f in flags} == {"iforest", "rules"}


def _admin() -> TestClient:
    with SessionLocal() as db:
        db.add(User(email="admin@chanakya.edu.in", password_hash=hash_password(PW), name="Admin",
                    handle="admin", role="admin"))  # fmt: skip
        db.commit()
    c = TestClient(app)
    c.post("/api/auth/login", json={"email": "admin@chanakya.edu.in", "password": PW})
    return c


def test_post_rate_limit_and_duplicate_flag():
    m = member("Rapid Poster")
    first = post(m, body="Join our hackathon this Friday at the main block!")
    dup = post(m, body="Join our hackathon this Friday at the main block!!")
    with SessionLocal() as db:
        flagged = db.scalars(select(Flag.entity_id).where(Flag.entity_type == "post")).all()
    assert [str(x) for x in flagged] == [dup["id"]] and first["id"] != dup["id"]
    for k in range(3):
        post(m, body=f"Different post number {k} about graph colouring")
    r = m.post("/api/posts", json={"type": "discussion", "body": "one more",
                                   "topic_ids": topic_ids("graph-theory")})  # fmt: skip
    assert r.status_code == 429


def test_admin_confirm_hides_content_and_dismiss_keeps_it():
    spammer, other = member("Spam Account"), member("Fine Account")
    p1, p2 = post(spammer), post(other)
    with SessionLocal() as db:
        for c, score in ((spammer, 0.7), (other, 0.6)):
            db.add(Flag(entity_type="user", entity_id=uuid.UUID(c.me["id"]), model="iforest",
                        score=score, reasons=[{"feature": "peak_24h", "label": "x"}]))  # fmt: skip
        db.commit()
    assert spammer.get("/api/admin/flags").status_code == 403
    admin = _admin()
    queue = admin.get("/api/admin/flags").json()
    assert [f["member"]["handle"] for f in queue] == [spammer.me["handle"], other.me["handle"]]
    assert admin.post(f"/api/admin/flags/{queue[0]['id']}", json={"action": "confirm"}).json()[
        "status"] == "confirmed"  # fmt: skip
    admin.post(f"/api/admin/flags/{queue[1]['id']}", json={"action": "dismiss"})
    assert admin.get("/api/admin/flags").json() == []
    assert other.get(f"/api/posts/{p1['id']}").status_code == 404  # hidden
    assert spammer.get(f"/api/posts/{p2['id']}").status_code == 200  # kept
    assert len(admin.get("/api/admin/flags?status=confirmed").json()) == 1
