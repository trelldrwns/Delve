import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from delve.core import ratelimit
from delve.core.deps import ACCESS_COOKIE, REFRESH_COOKIE, CurrentUser, Db
from delve.core.errors import ApiError
from delve.core.security import create_token, decode_token, hash_password, verify_password
from delve.core.settings import get_settings
from delve.db.models import User
from delve.db.repositories import free_handle, school_by_slug, user_by_email

router = APIRouter(prefix="/auth", tags=["auth"])

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
REFRESH_PATH = "/api/auth"


class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=80)
    role: Literal["student", "faculty", "researcher"]  # admins are never self-registered
    school_slug: str | None = None


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    name: str
    handle: str
    role: str
    school_id: uuid.UUID | None
    avatar_url: str | None
    onboarded_at: datetime | None


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_session(response: Response, user_id: uuid.UUID) -> None:
    s = get_settings()
    common = {"httponly": True, "samesite": "lax", "secure": s.cookie_secure}
    response.set_cookie(
        ACCESS_COOKIE,
        create_token(user_id, "access"),
        max_age=s.access_ttl_minutes * 60,
        path="/",
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        create_token(user_id, "refresh"),
        max_age=s.refresh_ttl_days * 86400,
        path=REFRESH_PATH,
        **common,
    )


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Db) -> UserOut:
    ratelimit.check("register", _client_ip(request), limit=10, per_seconds=3600)
    email = body.email.strip().lower()
    if user_by_email(db, email):
        raise ApiError(409, "An account with this email already exists.")
    school = school_by_slug(db, body.school_slug) if body.school_slug else None
    if body.school_slug and not school:
        raise ApiError(422, "Unknown school.")
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        name=body.name.strip(),
        handle=free_handle(db, body.name),
        role=body.role,
        school_id=school.id if school else None,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # concurrent sign-up with the same email or handle
        db.rollback()
        raise ApiError(409, "An account with this email already exists.") from None
    _set_session(response, user.id)
    return UserOut.model_validate(user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    email = body.email.strip().lower()
    ratelimit.check("login-ip", _client_ip(request), limit=20, per_seconds=300)
    ratelimit.check("login-email", email, limit=8, per_seconds=300)
    user = user_by_email(db, email)
    if not user or not verify_password(user.password_hash, body.password):
        raise ApiError(401, "Email or password is incorrect.")
    _set_session(response, user.id)
    return UserOut.model_validate(user)


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Db) -> UserOut:
    token = request.cookies.get(REFRESH_COOKIE)
    user_id = decode_token(token, "refresh") if token else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise ApiError(401, "Session expired. Sign in again.")
    # shortcut: stateless refresh tokens can't be revoked before expiry;
    # add a token_version column if revocation is needed
    _set_session(response, user.id)
    return UserOut.model_validate(user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=s.cookie_secure, httponly=True)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, secure=s.cookie_secure, httponly=True)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
