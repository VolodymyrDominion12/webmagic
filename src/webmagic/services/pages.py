from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from webmagic.domain.blocks import get_block_definition, validate_block_content
from webmagic.domain.models import Page, PageBlock, Redirect
from webmagic.services.seo import ResolvedBlock


async def get_published_page_by_slug(
    db: AsyncSession,
    slug: str,
    locale: str = "uk",
) -> Page | None:
    stmt = (
        select(Page)
        .where(
            Page.slug == slug,
            Page.locale == locale,
            Page.status == "published",
        )
        .options(
            selectinload(Page.blocks).selectinload(PageBlock.reusable_component),
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def list_published_landings(
    db: AsyncSession,
    locale: str = "uk",
) -> list[Page]:
    stmt = (
        select(Page)
        .where(
            Page.locale == locale,
            Page.status == "published",
            Page.page_type == "landing",
        )
        .order_by(Page.sitemap_priority.desc(), Page.created_at.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_published_sitemap_pages(db: AsyncSession) -> list[Page]:
    stmt = (
        select(Page)
        .where(Page.status == "published")
        .order_by(Page.sitemap_priority.desc(), Page.slug.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_translation_alternates(db: AsyncSession, page: Page) -> list[Page]:
    if page.translation_group_id is None:
        return [page]
    stmt = (
        select(Page)
        .where(
            Page.translation_group_id == page.translation_group_id,
            Page.status == "published",
        )
        .order_by(Page.locale.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_active_redirect(db: AsyncSession, path: str) -> Redirect | None:
    normalized = "/" + path.strip("/") if path.strip("/") else "/"
    stmt = select(Redirect).where(
        Redirect.from_path == normalized,
        Redirect.is_active.is_(True),
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


def resolve_page_blocks(page: Page) -> list[ResolvedBlock]:
    resolved: list[ResolvedBlock] = []
    ordered_blocks = sorted(page.blocks, key=lambda b: b.sort_order)
    for block in ordered_blocks:
        if not block.is_visible:
            continue
        raw_content = (
            block.reusable_component.content_json
            if block.reusable_component is not None
            else block.content_json
        )
        block_type = (
            block.reusable_component.block_type
            if block.reusable_component is not None
            else block.block_type
        )
        definition = get_block_definition(block_type)
        validated = validate_block_content(block_type, raw_content)
        resolved.append(
            ResolvedBlock(
                block_type=block_type,
                template_path=definition.template_path,
                anchor_id=block.anchor_id,
                content=validated,
            )
        )
    return resolved
