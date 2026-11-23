"""`make synth`: wipe the previous synthetic data, plant corpus ground truth through ingestion,
simulate the university, insert it, then write ground_truth/ and the sanity figures."""

import hashlib
import json
import logging
import random
import time
from pathlib import Path

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.orm import Session

from delve.core.security import hash_password
from delve.core.settings import get_settings
from delve.db.models import (
    Collection,
    Comment,
    Event,
    FollowTopic,
    FollowUser,
    MemberAuthorLink,
    Notification,
    Post,
    PostAttachment,
    PostTopic,
    Save,
    User,
    UserTopic,
    Vote,
)
from delve.ingest import load
from delve.ingest.bronze import Store
from delve.synth import corpus, report, university
from delve.synth.university import Scale

log = logging.getLogger("delve.synth")

# FK order
TABLES = (
    ("users", User),
    ("user_topics", UserTopic),
    ("follows_topic", FollowTopic),
    ("follows_user", FollowUser),
    ("member_author_links", MemberAuthorLink),
    ("collections", Collection),
    ("posts", Post),
    ("comments", Comment),
    ("post_topics", PostTopic),
    ("post_attachments", PostAttachment),
    ("votes", Vote),
    ("saves", Save),
    ("events", Event),
    ("notifications", Notification),
)


def clear(db: Session, store: Store) -> None:
    """Delete every synthetic row. Users cascade to their topics, follows, links, posts,
    comments, votes, saves, collections and notifications; events only SET NULL, so go first."""
    db.execute(text("delete from events where is_synthetic"))
    db.execute(text("delete from users where is_synthetic"))
    for kind, table in (("post", "posts"), ("comment", "comments")):  # votes have no target FK
        db.execute(
            text(
                f"delete from votes v where v.target_type = '{kind}' "
                f"and not exists (select 1 from {table} t where t.id = v.target_id)"
            )
        )
    db.commit()
    corpus.clear(db, store)
    refresh_save_counts(db)


def refresh_save_counts(db: Session) -> None:
    db.execute(
        text(
            "update papers p set save_count = coalesce(s.n, 0) from papers p2 "
            "left join (select paper_id, count(*) n from saves group by paper_id) s "
            "on s.paper_id = p2.id where p2.id = p.id and p.save_count <> coalesce(s.n, 0)"
        )
    )
    db.commit()


def insert_rows(db: Session, rows: dict[str, list[dict]], resolved: dict) -> None:
    for name, model in TABLES:
        university.as_utc(rows[name])
        for i in range(0, len(rows[name]), 2000):
            db.execute(insert(model), rows[name][i : i + 2000])
    if resolved:  # ORM bulk UPDATE by primary key
        db.execute(
            update(Post),
            [{"id": p, "resolved_comment_id": c, "is_resolved": True} for p, c in resolved.items()],
        )
    db.commit()
    refresh_save_counts(db)


def digest(rows: dict[str, list[dict]]) -> str:
    """Seed-stable fingerprint (excludes the salted password hash and corpus UUIDs)."""
    payload = {
        "users": [(u["handle"], u["email"], u["role"]) for u in rows["users"]],
        "posts": [(p["title"], p["body"], p["created_at"].isoformat()) for p in rows["posts"]],
        "comments": [c["body"] for c in rows["comments"]],
        "events": [(e["type"], e["ts"].isoformat(), e["query"]) for e in rows["events"]],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def generate(db: Session, store: Store, seed: int = 42, scale: Scale | None = None,
             truth_dir: Path | None = None, figures_dir: Path | None = None) -> dict:  # fmt: skip
    t0 = time.perf_counter()
    scale = scale or Scale()
    clear(db, store)
    load.assign_topics(db)  # members and posts need paper topics
    planted = corpus.plant(
        db, store, random.Random(seed), scale.duplicates, scale.variants, scale.homonyms
    )
    world = university.load_world(db)
    pw = hash_password(get_settings().seed_password)
    uni, resolved = university.build(world, random.Random(seed + 1), scale, pw)
    fingerprint = digest(uni.rows)
    insert_rows(db, uni.rows, resolved)
    truth = report.write_truth(db, truth_dir, planted, uni.spam, scale, seed) if truth_dir else {}
    figs = report.figures(db, figures_dir, scale) if figures_dir else []

    def count(model) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.is_synthetic))

    summary = {
        "seed": seed,
        "members": count(User),
        "posts": count(Post),
        "comments": count(Comment),
        "events": count(Event),
        "saves": count(Save),
        "votes": count(Vote),
        "follows": count(FollowUser),
        "collections": count(Collection),
        "resolved_questions": len(resolved),
        **truth,
        "demo_accounts": uni.demo,
        "figures": figs,
        "digest": fingerprint,
        "seconds": round(time.perf_counter() - t0, 1),
    }
    log.info("synth", extra={k: v for k, v in summary.items() if not isinstance(v, dict | list)})
    return summary
