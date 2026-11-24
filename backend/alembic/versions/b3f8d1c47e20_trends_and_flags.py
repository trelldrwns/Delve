"""topic_daily; one trend alert per (topic, day, method); one flag per (entity, model)

The trends and spam jobs recompute everything nightly and upsert, so a reviewer's
acknowledged / dismissed / confirmed status survives the rerun.

Revision ID: b3f8d1c47e20
Revises: 7a1c2e9d4b10
Create Date: 2026-11-24 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3f8d1c47e20"
down_revision: str | None = "7a1c2e9d4b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "topic_daily",
        sa.Column("topic_id", sa.UUID(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        *(
            sa.Column(c, sa.Integer(), server_default="0", nullable=False)
            for c in ("posts", "saves", "searches", "views", "total", "members")
        ),  # fmt: skip
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),  # fmt: skip
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),  # fmt: skip
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            ondelete="CASCADE",
            name=op.f("fk_topic_daily_topic_id_topics"),
        ),  # fmt: skip
        sa.PrimaryKeyConstraint("topic_id", "day", name=op.f("pk_topic_daily")),
    )
    op.create_unique_constraint(
        "uq_trend_alerts_topic_id_day_method", "trend_alerts", ["topic_id", "day", "method"]
    )
    op.create_unique_constraint(
        "uq_flags_entity_type_entity_id_model", "flags", ["entity_type", "entity_id", "model"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_flags_entity_type_entity_id_model", "flags")
    op.drop_constraint("uq_trend_alerts_topic_id_day_method", "trend_alerts")
    op.drop_table("topic_daily")
