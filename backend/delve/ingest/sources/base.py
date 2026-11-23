"""Shared connector base: per-source token bucket, retries with backoff + jitter, polite
User-Agent, and the bronze write. Every response is stored before anything parses it."""

import hashlib
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from delve.core.settings import get_settings
from delve.ingest.bronze import Store, bronze_key, write_bronze

SECRET_PARAMS = {"api_key"}
SECRET_HEADERS = {"x-api-key", "authorization"}


class RetryableStatus(Exception):
    """429 or 5xx: worth another try after a backoff."""


def redact(text: str) -> str:
    for secret in get_settings().secrets:
        text = text.replace(secret, "***")
    return text


def user_agent() -> str:
    email = get_settings().contact_email
    contact = f"; mailto:{email}" if email else ""
    return f"Delve/0.1 (Chanakya University research commons{contact})"


class TokenBucket:
    """`rate` requests per second, bursts up to `capacity`. Thread-safe."""

    def __init__(
        self,
        rate: float,
        capacity: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rate, self.capacity = rate, capacity
        self.tokens = capacity
        self.clock, self.sleep = clock, sleep
        self.last = clock()
        self.lock = threading.Lock()

    def acquire(self) -> None:
        with self.lock:
            now = self.clock()
            self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
            self.last = now
            if self.tokens >= 1:
                self.tokens -= 1
                return
            wait = (1 - self.tokens) / self.rate
            self.sleep(wait)
            self.tokens, self.last = 0.0, now + wait


_buckets: dict[str, TokenBucket] = {}  # one bucket per source, shared by every connector instance


class Connector:
    source: str
    ext = "json"
    rate = 1.0  # requests per second
    timeout = 30.0  # seconds per request
    max_wait = 30  # longest backoff between retries, seconds

    def __init__(
        self,
        store: Store,
        run_id: str,
        client: httpx.Client | None = None,
        retry_wait: Callable | None = None,
    ) -> None:
        self.store, self.run_id = store, run_id
        self.client = client or httpx.Client(timeout=self.timeout, follow_redirects=True)
        self.client.headers["User-Agent"] = user_agent()
        self.retry_wait = retry_wait or wait_random_exponential(multiplier=1, max=self.max_wait)
        self.bucket = _buckets.setdefault(self.source, TokenBucket(self.rate))
        self.keys: list[str] = []  # bronze keys written by this connector, in fetch order

    def auth_params(self) -> dict:
        return {}

    def auth_headers(self) -> dict:
        return {}

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        json_body: object = None,
        headers: dict | None = None,
    ) -> httpx.Response:
        """Send with retries; store a 2xx body in bronze; return the response (304: not stored)."""
        params = {**(params or {}), **self.auth_params()}
        headers = {**(headers or {}), **self.auth_headers()}
        for attempt in Retrying(
            retry=retry_if_exception_type((httpx.TransportError, RetryableStatus)),
            wait=self.retry_wait,
            stop=stop_after_attempt(5),
            reraise=True,
        ):
            with attempt:
                self.bucket.acquire()
                resp = self.client.request(
                    method, url, params=params, json=json_body, headers=headers
                )
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise RetryableStatus(f"{self.source} HTTP {resp.status_code}")
        if resp.status_code == 304:
            return resp
        resp.raise_for_status()

        when = datetime.now(UTC)
        key = bronze_key(self.source, self.run_id, len(self.keys) + 1, self.ext, when)
        write_bronze(self.store, key, resp.content, self._meta(resp, params, json_body, when))
        self.keys.append(key)
        return resp

    def _meta(self, resp: httpx.Response, params: dict, body: object, when: datetime) -> dict:
        url = resp.request.url
        for p in SECRET_PARAMS:
            url = url.copy_remove_param(p)
        return {
            "source": self.source,
            "run_id": self.run_id,
            "method": resp.request.method,
            "url": str(url),
            "params": {k: v for k, v in params.items() if k not in SECRET_PARAMS},
            "body": body,
            "status": resp.status_code,
            "headers": {
                k: v
                for k, v in resp.headers.items()
                if k.lower() not in SECRET_HEADERS and k.lower() != "set-cookie"
            },
            "fetched_at": when.isoformat(),
            "sha256": hashlib.sha256(resp.content).hexdigest(),
        }
