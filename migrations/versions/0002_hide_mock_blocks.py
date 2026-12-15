"""Hide placeholder (mock) blocks and strip mock labels from hero content.

- Hides cases, testimonials and stats blocks (mock content; stats duplicated the hero).
- Copies the stats block's platform list into the page hero as ``platforms``.
- Removes " (мок)" from hero proof badges and replaces mock hero stats with a real offer.

Revision ID: 0002_hide_mock_blocks
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0002_hide_mock_blocks"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MOCK_BLOCK_TYPES = ("cases", "testimonials", "stats")
MOCK_MARK = "(мок)"
HONEST_STAT = {"value": "0 грн", "label": "діагностика та оцінка"}


def _clean_hero(content: dict[str, Any], platforms: list[str] | None) -> dict[str, Any]:
    badge = content.get("proof_badge")
    if isinstance(badge, str) and MOCK_MARK in badge:
        content["proof_badge"] = badge.replace(MOCK_MARK, "").strip()
    stats = content.get("stats")
    if isinstance(stats, list):
        content["stats"] = [
            dict(HONEST_STAT) if MOCK_MARK in str(item.get("label", "")) else item for item in stats
        ]
    if platforms and not content.get("platforms"):
        content["platforms"] = platforms
    return content


def upgrade() -> None:
    conn = op.get_bind()

    stats_rows = conn.execute(
        sa.text("SELECT page_id, content_json FROM page_blocks WHERE block_type = 'stats'")
    ).fetchall()
    platforms_by_page = {
        row.page_id: list(row.content_json.get("logos") or []) for row in stats_rows
    }

    hero_rows = conn.execute(
        sa.text("SELECT id, page_id, content_json FROM page_blocks WHERE block_type = 'hero'")
    ).fetchall()
    for row in hero_rows:
        cleaned = _clean_hero(dict(row.content_json), platforms_by_page.get(row.page_id))
        if cleaned != row.content_json:
            conn.execute(
                sa.text("UPDATE page_blocks SET content_json = CAST(:c AS jsonb) WHERE id = :id"),
                {"c": json.dumps(cleaned, ensure_ascii=False), "id": row.id},
            )

    conn.execute(
        sa.text("UPDATE page_blocks SET is_visible = false WHERE block_type IN :types").bindparams(
            sa.bindparam("types", expanding=True)
        ),
        {"types": list(MOCK_BLOCK_TYPES)},
    )


def downgrade() -> None:
    # Content cleanup is not reverted; only block visibility is restored.
    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE page_blocks SET is_visible = true WHERE block_type IN :types").bindparams(
            sa.bindparam("types", expanding=True)
        ),
        {"types": list(MOCK_BLOCK_TYPES)},
    )
