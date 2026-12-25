"""sources table

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    status_enum = postgresql.ENUM(
        "pending", "processing", "ready", "failed", "rejected", name="source_status"
    )
    status_enum.create(op.get_bind(), checkfirst=True)
    status_enum_no_create = postgresql.ENUM(
        "pending", "processing", "ready", "failed", "rejected",
        name="source_status", create_type=False,
    )

    op.create_table(
        "sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner", sa.String(255), nullable=False),
        sa.Column("repo", sa.String(255), nullable=False),
        sa.Column("ref", sa.String(255), nullable=False, server_default="HEAD"),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("status", status_enum_no_create, nullable=False, server_default="pending"),
        sa.Column("allowed_roles", postgresql.ARRAY(sa.String), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("files_indexed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("chunks_indexed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sources")
    postgresql.ENUM(name="source_status").drop(op.get_bind(), checkfirst=True)
