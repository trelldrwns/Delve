"""Password hashing (argon2id) and JWT access/refresh tokens."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from delve.core.settings import get_settings

TokenKind = Literal["access", "refresh"]
_hasher = PasswordHasher()
_ALG = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        return False


def create_token(user_id: uuid.UUID, kind: TokenKind) -> str:
    s = get_settings()
    ttl = (
        timedelta(minutes=s.access_ttl_minutes)
        if kind == "access"
        else timedelta(days=s.refresh_ttl_days)
    )
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "kind": kind, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, s.secret_key, algorithm=_ALG)


def decode_token(token: str, kind: TokenKind) -> uuid.UUID | None:
    """User id if the token is valid, unexpired and of the right kind; otherwise None."""
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[_ALG])
        if payload.get("kind") != kind:
            return None
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
