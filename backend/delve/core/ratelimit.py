"""Sliding-window rate limiter.

shortcut: in-process memory, so limits are per API process and reset on restart;
move to Postgres or Redis if the API ever runs more than one process.
"""

import time
from collections import defaultdict, deque

from delve.core.errors import ApiError

_hits: dict[str, deque[float]] = defaultdict(deque)


def check(bucket: str, key: str, limit: int, per_seconds: float) -> None:
    """Record one hit for (bucket, key); raise 429 if it exceeds `limit` within the window."""
    now = time.monotonic()
    q = _hits[f"{bucket}:{key}"]
    while q and now - q[0] > per_seconds:
        q.popleft()
    if len(q) >= limit:
        retry = int(per_seconds - (now - q[0])) + 1
        raise ApiError(429, f"Too many attempts. Try again in {retry}s.")
    q.append(now)


def reset() -> None:
    _hits.clear()
