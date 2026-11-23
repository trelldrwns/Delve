"""is_synthetic on papers and paper_sources

Planted duplicates and homonym papers (phase 3) enter through the ingestion path, so the
paper tables need the same flag as member-generated tables: synthetic rows stay removable
without a schema change.

Revision ID: 7a1c2e9d4b10
Revises: 3285be55e283
Create Date: 2026-11-23 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7a1c2e9d4b10"
down_revision: str | None = "3285be55e283"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("papers", "paper_sources")


def upgrade() -> None:
    for t in TABLES:
        op.add_column(
            t,
            sa.Column(
                "is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False
            ),
        )


def downgrade() -> None:
    for t in TABLES:
        op.drop_column(t, "is_synthetic")
