from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.domain.schemas import BlockPublicResponse, PagePublicResponse
from webmagic.services.pages import get_published_page_by_slug, resolve_page_blocks
from webmagic.services.seo import build_page_url

router = APIRouter(prefix="/api/v1/pages", tags=["pages-api"])


@router.get("/{slug}", response_model=PagePublicResponse)
async def get_page_json(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    locale: Annotated[str, Query(pattern="^(uk|en)$")] = "uk",
) -> PagePublicResponse:
    normalized_slug = "" if slug == "home" else slug.strip("/")
    page = await get_published_page_by_slug(db, slug=normalized_slug, locale=locale)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")

    resolved_blocks = resolve_page_blocks(page)
    visible_db_blocks = [b for b in sorted(page.blocks, key=lambda x: x.sort_order) if b.is_visible]
    blocks_payload = [
        BlockPublicResponse(
            id=db_block.id,
            block_type=resolved.block_type,
            anchor_id=resolved.anchor_id,
            sort_order=db_block.sort_order,
            content=resolved.content.model_dump(),
        )
        for db_block, resolved in zip(visible_db_blocks, resolved_blocks, strict=True)
    ]

    canonical_url = page.canonical_url or build_page_url(
        settings.canonical_base_url, page.locale, page.slug
    )

    return PagePublicResponse(
        id=page.id,
        slug=page.slug,
        locale=page.locale,
        page_type=page.page_type,
        category=page.category,
        h1=page.h1,
        seo_title=page.seo_title,
        seo_description=page.seo_description,
        canonical_url=canonical_url,
        updated_at=page.updated_at,
        blocks=blocks_payload,
    )
