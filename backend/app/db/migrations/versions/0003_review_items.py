"""review_items table

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    status_enum = postgresql.ENUM(
        "pending", "approved", "edited", "rejected", name="review_item_status"
    )
    status_enum.create(op.get_bind(), checkfirst=True)
    status_enum_no_create = postgresql.ENUM(
        "pending", "approved", "edited", "rejected",
        name="review_item_status", create_type=False,
    )

    op.create_table(
        "review_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", sa.String(64), nullable=False, unique=True),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("draft_answer", sa.Text, nullable=False),
        sa.Column("evidence", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("groundedness", sa.Float, nullable=True),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("status", status_enum_no_create, nullable=False, server_default="pending"),
        sa.Column("final_answer", sa.Text, nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("review_items")
    postgresql.ENUM(name="review_item_status").drop(op.get_bind(), checkfirst=True)
