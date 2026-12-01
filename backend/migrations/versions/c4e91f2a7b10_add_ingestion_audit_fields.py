"""add ingestion batch audit fields

Revision ID: c4e91f2a7b10
Revises: 7316a28bb773
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c4e91f2a7b10"
down_revision: Union[str, Sequence[str], None] = "7316a28bb773"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ingestion_batches",
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "ingestion_batches",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "ingestion_batches",
        sa.Column("error_message", sa.String(length=1000), nullable=True),
    )

    # Existing batches were committed synchronously as COMPLETED.
    op.execute(
        "UPDATE ingestion_batches "
        "SET started_at = created_at, completed_at = created_at "
        "WHERE status = 'COMPLETED'"
    )
    op.create_index(
        "ix_ingestion_batches_status",
        "ingestion_batches",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_batches_status", table_name="ingestion_batches")
    op.drop_column("ingestion_batches", "error_message")
    op.drop_column("ingestion_batches", "completed_at")
    op.drop_column("ingestion_batches", "started_at")
