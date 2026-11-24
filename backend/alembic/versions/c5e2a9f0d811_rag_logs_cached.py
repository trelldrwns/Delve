"""rag_logs.cached: whether the answer was replayed from llm_cache

Latency reported by the RAG evaluation reads only real provider calls (cached = false).

Revision ID: c5e2a9f0d811
Revises: b3f8d1c47e20
Create Date: 2026-11-24 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5e2a9f0d811"
down_revision: str | None = "b3f8d1c47e20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rag_logs", sa.Column("cached", sa.Boolean(), server_default=sa.false(), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("rag_logs", "cached")
