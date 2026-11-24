"""Tests run against a separate `delve_test` database on the compose Postgres.

`make test` starts the db container first.
"""

import os

import psycopg
import pytest

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://delve:delve@localhost:5433/delve_test"
)
os.environ["DATABASE_URL"] = TEST_DB  # must be set before delve.db.session creates the engine
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")
# ingestion tests use their own MinIO buckets and fake credentials
os.environ.update(
    MINIO_ENDPOINT=os.environ.get("TEST_MINIO_ENDPOINT", "localhost:9010"),  # .env says minio:9000
    BRONZE_BUCKET="test-bronze",
    SILVER_BUCKET="test-silver",
    OPENALEX_API_KEY="test-oa-key",
    SEMANTIC_SCHOLAR_API_KEY="test-s2-key",
    CONTACT_EMAIL="tests@example.org",
)


def _ensure_database() -> None:
    url = TEST_DB.replace("postgresql+psycopg://", "postgresql://")
    admin_url, name = url.rsplit("/", 1)
    with psycopg.connect(f"{admin_url}/postgres", autocommit=True) as conn:
        if not conn.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
            conn.execute(f'create database "{name}"')


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    from alembic import command
    from alembic.config import Config

    _ensure_database()
    command.upgrade(Config("alembic.ini"), "head")


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Hash-based unit vectors: deterministic, and no 90 MB model load in tests."""
    import hashlib

    out = []
    for t in texts:
        d = hashlib.sha256(t.encode()).digest()
        v = [(d[i % 32] - 127.5) / 127.5 for i in range(384)]
        n = sum(x * x for x in v) ** 0.5
        out.append([x / n for x in v])
    return out


@pytest.fixture(autouse=True)
def _fake_embeddings(monkeypatch):
    from delve.text import embeddings

    monkeypatch.setattr(embeddings, "embed", fake_embed)


@pytest.fixture(autouse=True)
def _clean(_schema: None):
    from delve.core import ratelimit

    ratelimit.reset()
    truncate_all()
    yield


def truncate_all() -> None:
    from sqlalchemy import text

    from delve.db.reference import seed_reference
    from delve.db.session import SessionLocal

    with SessionLocal() as db:
        tables = db.scalars(
            text(
                "select tablename from pg_tables "
                "where schemaname='public' and tablename<>'alembic_version'"
            )
        ).all()
        db.execute(text(f"truncate {', '.join(tables)} restart identity cascade"))
        db.commit()
        seed_reference(db)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from delve.main import app

    return TestClient(app)
