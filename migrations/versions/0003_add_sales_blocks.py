"""Add sales blocks: comparison table + FAQ on home, CTA strip on landings.

- Home: "comparison" after "ai_solution", "faq" before "cta_form" (if the page has none).
- Landings: "cta_strip" after "pain_points" (urgent variant for the rescue landing).

Content comes from webmagic.services.seed_sales_blocks so fresh installs (seed) and
existing databases get the same blocks. Pages that already have the block type are skipped.

Revision ID: 0003_add_sales_blocks
Revises: 0002_hide_mock_blocks
Create Date: 2026-12-15
"""

import json
import uuid
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

from webmagic.services.seed_sales_blocks import HOME_COMPARISON, HOME_FAQ, strip_for_category

revision: str = "0003_add_sales_blocks"
down_revision: str | Sequence[str] | None = "0002_hide_mock_blocks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_BLOCK_ANCHORS = {"comparison": "comparison", "faq": "faq", "cta_strip": "help-now"}


def _insert_block(
    conn: sa.Connection,
    page_id: uuid.UUID,
    block_type: str,
    content: dict[str, Any],
    *,
    after: str | None = None,
    before: str | None = None,
) -> None:
    rows = conn.execute(
        sa.text(
            "SELECT block_type, sort_order FROM page_blocks "
            "WHERE page_id = :pid ORDER BY sort_order, created_at"
        ),
        {"pid": page_id},
    ).fetchall()
    if any(r.block_type == block_type for r in rows):
        return

    after_orders = [r.sort_order for r in rows if r.block_type == after] if after else []
    before_orders = [r.sort_order for r in rows if r.block_type == before] if before else []
    if after_orders:
        position = after_orders[0] + 1
    elif before_orders:
        position = before_orders[0]
    else:
        position = (max((r.sort_order for r in rows), default=-1)) + 1

    conn.execute(
        sa.text(
            "UPDATE page_blocks SET sort_order = sort_order + 1 "
            "WHERE page_id = :pid AND sort_order >= :pos"
        ),
        {"pid": page_id, "pos": position},
    )
    conn.execute(
        sa.text(
            "INSERT INTO page_blocks "
            "(id, page_id, block_type, anchor_id, sort_order, is_visible, content_json) "
            "VALUES (:id, :pid, :bt, :anchor, :pos, true, CAST(:content AS jsonb))"
        ),
        {
            "id": uuid.uuid4(),
            "pid": page_id,
            "bt": block_type,
            "anchor": NEW_BLOCK_ANCHORS[block_type],
            "pos": position,
            "content": json.dumps(content, ensure_ascii=False),
        },
    )


def upgrade() -> None:
    conn = op.get_bind()
    pages = conn.execute(sa.text("SELECT id, page_type, category FROM pages")).fetchall()
    for page in pages:
        if page.page_type == "home":
            _insert_block(conn, page.id, "comparison", HOME_COMPARISON, after="ai_solution")
            _insert_block(conn, page.id, "faq", HOME_FAQ, before="cta_form")
        elif page.page_type == "landing":
            has_pain_points = conn.execute(
                sa.text(
                    "SELECT 1 FROM page_blocks WHERE page_id = :pid AND block_type = 'pain_points'"
                ),
                {"pid": page.id},
            ).first()
            if has_pain_points:
                _insert_block(
                    conn,
                    page.id,
                    "cta_strip",
                    strip_for_category(page.category),
                    after="pain_points",
                )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM page_blocks WHERE block_type IN ('comparison', 'cta_strip')"))
    conn.execute(
        sa.text(
            "DELETE FROM page_blocks b USING pages p "
            "WHERE b.page_id = p.id AND p.page_type = 'home' "
            "AND b.block_type = 'faq' AND b.anchor_id = 'faq'"
        )
    )
