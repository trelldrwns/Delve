"""Nightly recommendations job (`make jobs JOBS=recs`): papers, posts and people for every member
into `recs_cache`, and "members who saved this also saved" into `paper_also_saved`."""

import logging
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import PaperAlsoSaved, RecsCache, User
from delve.recs import papers, people, posts

log = logging.getLogger("delve.recs")
K_PAPERS, K_POSTS, K_PEOPLE = 50, 50, 20


def paper_items(recs: list[papers.Rec]) -> list[dict]:
    return [
        {"id": str(r.id), "score": round(r.score, 4), "reason": r.reason, "method": r.method}
        for r in recs
    ]


def upsert_cache(db: Session, rows: list[dict]) -> None:
    if rows:
        stmt = insert(RecsCache).values(rows)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "kind"],
                set_={
                    "items": stmt.excluded["items"],
                    "computed_at": func.now(),
                    "updated_at": func.now(),
                },
            )  # fmt: skip
        )


def run(db: Session, store=None) -> dict:
    now = datetime.now(UTC)
    w = papers.build(db, papers.load_saves(db), now)
    pool = posts.pool(db, now)
    members = db.scalars(select(User).where(User.role != "admin").order_by(User.id)).all()
    rows = []
    for m in members:
        u = w.users[m.id]
        rows.append(
            {
                "user_id": m.id,
                "kind": "papers",
                "items": paper_items(papers.recommend(w, u, K_PAPERS)),
            }
        )
        rows.append(
            {
                "user_id": m.id,
                "kind": "posts",
                "items": posts.recommend(
                    pool, m.id, papers.profile(w, u), papers.user_topics(w, u), K_POSTS
                ),
            }
        )
        rows.append({"user_id": m.id, "kind": "people", "items": [
            {"id": str(uid), "reason": why} for uid, why in people.recommend(db, m, limit=K_PEOPLE)
        ]})  # fmt: skip
    db.execute(delete(RecsCache))
    upsert_cache(db, rows)

    also, methods = [], {}
    for i in map(int, w.ii_items):
        items, method = papers.also_saved(w, i)
        if items:
            also.append({"paper_id": w.ids[i], "items": items, "method": method})
            methods[method] = methods.get(method, 0) + 1
    db.execute(delete(PaperAlsoSaved))
    if also:
        db.execute(insert(PaperAlsoSaved).values(also))
    db.commit()
    out = {
        "members": len(members),
        "itemsets": w.itemsets,
        "rules": len(w.rules),
        "also_saved": len(also),
        "also_saved_methods": methods,
    }
    log.info("recs", extra=out)
    return out
