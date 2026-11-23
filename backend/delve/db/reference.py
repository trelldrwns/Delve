"""Seed schools and topics from config/schools_topics.yaml.

Idempotent: `python -m delve.db.reference`.
"""

import logging
import re
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.core.logging import setup_logging
from delve.core.settings import get_settings
from delve.db.models import School, Topic
from delve.db.session import SessionLocal

log = logging.getLogger("delve.reference")


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def seed_reference(db: Session, path: Path | None = None) -> tuple[int, int]:
    path = path or Path(get_settings().config_dir) / "schools_topics.yaml"
    cfg = yaml.safe_load(path.read_text())
    n_topics = 0
    for s in cfg["schools"]:
        db.execute(
            insert(School)
            .values(slug=s["slug"], name=s["name"])
            .on_conflict_do_update(index_elements=["slug"], set_={"name": s["name"]})
        )
        school_id = db.scalar(select(School.id).where(School.slug == s["slug"]))
        for name in s["topics"]:
            # a topic shared by two schools keeps its first school (topics are global tags)
            db.execute(
                insert(Topic)
                .values(slug=slugify(name), name=name, school_id=school_id)
                .on_conflict_do_nothing(index_elements=["slug"])
            )
            n_topics += 1
    db.commit()
    return len(cfg["schools"]), n_topics


if __name__ == "__main__":
    setup_logging()
    with SessionLocal() as session:
        schools, topics = seed_reference(session)
    log.info("reference data seeded", extra={"schools": schools, "topics": topics})
