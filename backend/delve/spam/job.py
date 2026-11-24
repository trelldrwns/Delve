"""Nightly spam job (`make jobs JOBS=spam`): score every member, upsert `flags` for the admin
queue. Runs before PageRank, whose spam guard reads these flags.

iforest flags  score >= FLAG_SCORE (0.5: the Isolation Forest paper's boundary, where an
               account is isolated faster than an average point; not tuned on the planted set)
rules flags    any baseline rule fired

Upsert on (entity_type, entity_id, model): a reviewer's confirmed / dismissed status stays.
Open user flags that no longer fire are removed. Post-level flags from the post-create check
(`spam/check.py`) are left alone.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import Flag
from delve.spam import features, model

log = logging.getLogger("delve.spam")
FLAG_SCORE = 0.5


def run(db: Session, store=None) -> dict:
    t = features.compute(db, datetime.now(UTC))
    scores = model.iforest(t)
    rules = model.rules(t)
    rows = []
    for i, uid in enumerate(t.users):
        if scores[i] >= FLAG_SCORE:
            score, why = round(float(scores[i]), 4), model.reasons(t, i)
            rows.append({"entity_type": "user", "entity_id": uid, "model": "iforest",
                         "score": score, "reasons": why})  # fmt: skip
        if rules[i][0] > 0:
            rows.append({"entity_type": "user", "entity_id": uid, "model": "rules",
                         "score": round(rules[i][0], 4), "reasons": rules[i][1]})  # fmt: skip
    keep = {(r["entity_id"], r["model"]) for r in rows}
    open_flags = db.scalars(select(Flag).where(Flag.entity_type == "user", Flag.status == "open"))
    stale = [f.id for f in open_flags if (f.entity_id, f.model) not in keep]
    if stale:
        db.execute(delete(Flag).where(Flag.id.in_(stale)))
    if rows:
        stmt = insert(Flag).values(rows)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["entity_type", "entity_id", "model"],
                set_={
                    "score": stmt.excluded.score,
                    "reasons": stmt.excluded.reasons,
                    "updated_at": func.now(),
                },  # fmt: skip
            )
        )
    db.commit()
    out = {
        "scored": int(t.active.sum()),
        "iforest": sum(r["model"] == "iforest" for r in rows),
        "rules": sum(r["model"] == "rules" for r in rows),
        "removed": len(stale),
    }
    log.info("spam", extra=out)
    return out
