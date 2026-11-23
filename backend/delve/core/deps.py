from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from delve.core.errors import ApiError
from delve.core.security import decode_token
from delve.db.models import User
from delve.db.session import SessionLocal

ACCESS_COOKIE = "delve_access"
REFRESH_COOKIE = "delve_refresh"


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    user_id = decode_token(token, "access") if token else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise ApiError(401, "Sign in to continue.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: str) -> Callable[[User], User]:
    def guard(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ApiError(403, "You don't have access to this.")
        return user

    return guard


AdminUser = Annotated[User, Depends(require_role("admin"))]
