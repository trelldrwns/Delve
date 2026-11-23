"""Small query helpers shared by the API routers."""

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from delve.db.models import School, User


def user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def school_by_slug(db: Session, slug: str) -> School | None:
    return db.scalar(select(School).where(School.slug == slug))


def free_handle(db: Session, name: str) -> str:
    """A unique handle derived from a name: 'Ananya Rao' -> 'ananyarao', then 'ananyarao2', ..."""
    base = re.sub(r"[^a-z0-9]", "", name.lower())[:20] or "member"
    taken = set(db.scalars(select(User.handle).where(User.handle.like(f"{base}%"))))
    if base not in taken:
        return base
    n = 2
    while f"{base}{n}" in taken:
        n += 1
    return f"{base}{n}"
