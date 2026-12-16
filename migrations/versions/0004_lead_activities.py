"""Add lead_activities: notes and status history for the lead workspace (SPEC-007).

Revision ID: 0004_lead_activities
Revises: 0003_add_sales_blocks
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_lead_activities"
down_revision: str | Sequence[str] | None = "0003_add_sales_blocks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lead_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "lead_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("old_status", sa.String(length=24), nullable=True),
        sa.Column("new_status", sa.String(length=24), nullable=True),
        sa.Column("author_email", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("kind IN ('note', 'status_change')", name="ck_lead_activities_kind"),
    )
    op.create_index(
        "idx_lead_activities_lead_created",
        "lead_activities",
        ["lead_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_lead_activities_lead_created", table_name="lead_activities")
    op.drop_table("lead_activities")
