"""Initial WebMagic schema (SPEC-001).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False, server_default="uk"),
        sa.Column("page_type", sa.String(length=32), nullable=False, server_default="landing"),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("internal_title", sa.String(length=200), nullable=False),
        sa.Column("h1", sa.String(length=200), nullable=False),
        sa.Column("seo_title", sa.String(length=120), nullable=False),
        sa.Column("seo_description", sa.String(length=320), nullable=False),
        sa.Column("seo_robots", sa.String(length=64), nullable=False, server_default="index,follow"),
        sa.Column("canonical_url", sa.String(length=300), nullable=True),
        sa.Column("og_image_url", sa.String(length=300), nullable=True),
        sa.Column("schema_service_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("sitemap_priority", sa.Numeric(precision=2, scale=1), nullable=False, server_default="0.8"),
        sa.Column("translation_group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("locale", "slug", name="uq_pages_locale_slug"),
        sa.CheckConstraint("slug ~ '^[a-z0-9-]*$'", name="ck_pages_slug_format"),
    )
    op.create_index("idx_pages_status_locale", "pages", ["status", "locale"])

    op.create_table(
        "reusable_components",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("block_type", sa.String(length=48), nullable=False),
        sa.Column("content_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "page_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "page_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("block_type", sa.String(length=48), nullable=False),
        sa.Column(
            "reusable_component_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("reusable_components.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("anchor_id", sa.String(length=64), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "content_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_page_blocks_page_order", "page_blocks", ["page_id", "sort_order"])

    op.create_table(
        "audit_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("target_url", sa.String(length=500), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("ttfb_ms", sa.Integer(), nullable=True),
        sa.Column("health_score", sa.Integer(), nullable=True),
        sa.Column(
            "checks_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("client_ip_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "source_page_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_slug", sa.String(length=160), nullable=True),
        sa.Column("client_name", sa.String(length=120), nullable=False),
        sa.Column("contact", sa.String(length=160), nullable=False),
        sa.Column("contact_channel", sa.String(length=24), nullable=False, server_default="telegram"),
        sa.Column("site_url", sa.String(length=300), nullable=True),
        sa.Column("problem_description", sa.Text(), nullable=True),
        sa.Column("selected_package", sa.String(length=120), nullable=True),
        sa.Column(
            "audit_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audit_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "utm_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="new"),
        sa.Column("telegram_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "redirects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("from_path", sa.String(length=300), nullable=False, unique=True),
        sa.Column("to_path", sa.String(length=300), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False, server_default="301"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "admin_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(length=160), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("admin_users")
    op.drop_table("redirects")
    op.drop_table("leads")
    op.drop_table("audit_runs")
    op.drop_index("idx_page_blocks_page_order", table_name="page_blocks")
    op.drop_table("page_blocks")
    op.drop_table("reusable_components")
    op.drop_index("idx_pages_status_locale", table_name="pages")
    op.drop_table("pages")
