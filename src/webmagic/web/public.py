from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.redis import page_cache
from webmagic.domain.models import Page
from webmagic.services.pages import (
    get_active_redirect,
    get_published_page_by_slug,
    get_translation_alternates,
    list_published_landings,
    list_published_sitemap_pages,
    resolve_page_blocks,
)
from webmagic.services.seo import (
    SEOContext,
    build_seo_context,
    render_robots_txt,
    render_sitemap_xml,
)
from webmagic.web.templating import templates

router = APIRouter(tags=["public"])


def _render_not_found(request: Request, locale: str = "uk") -> HTMLResponse:
    seo = SEOContext(
        locale=locale,
        og_locale="uk_UA" if locale == "uk" else "en_US",
        title=f"Сторінку не знайдено — {settings.app_name}",
        description="Запитувану сторінку не знайдено на сайті WebMagic.",
        robots="noindex, nofollow",
        canonical_url=f"{settings.canonical_base_url}/",
        og_image_url=f"{settings.canonical_base_url}/static/images/og-default.svg",
        hreflang_links=[],
        json_ld_raw="{}",
    )
    return templates.TemplateResponse(
        request=request,
        name="404.html",
        context={
            "seo": seo,
            "site_name": settings.app_name,
            "contact_telegram_url": settings.contact_telegram_url,
            "contact_email": settings.contact_email,
        },
        status_code=404,
    )


async def _render_published_page(
    request: Request,
    db: AsyncSession,
    page: Page,
    is_preview: bool = False,
) -> str:
    resolved_blocks = resolve_page_blocks(page)
    alternates = await get_translation_alternates(db, page)
    seo = build_seo_context(
        page=page,
        resolved_blocks=resolved_blocks,
        alternates=alternates,
        is_preview=is_preview,
    )
    published_landings = (
        await list_published_landings(db, locale=page.locale) if page.page_type == "home" else []
    )
    template = templates.env.get_template("page.html")
    return template.render(
        request=request,
        page=page,
        blocks=resolved_blocks,
        seo=seo,
        published_landings=published_landings,
        site_name=settings.app_name,
        contact_telegram_url=settings.contact_telegram_url,
        contact_email=settings.contact_email,
    )


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt() -> PlainTextResponse:
    return PlainTextResponse(render_robots_txt(), media_type="text/plain; charset=utf-8")


@router.get("/sitemap.xml")
async def sitemap_xml(db: Annotated[AsyncSession, Depends(get_db)]) -> Response:
    cache_key = page_cache.sitemap_key()
    cached = await page_cache.get(cache_key)
    if cached is not None:
        return Response(content=cached, media_type="application/xml; charset=utf-8")

    pages = await list_published_sitemap_pages(db)
    xml_body = render_sitemap_xml(pages)
    await page_cache.set(cache_key, xml_body)
    return Response(content=xml_body, media_type="application/xml; charset=utf-8")


@router.get("/", response_class=HTMLResponse)
async def home_page(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    locale = settings.default_locale
    cache_key = page_cache.page_key(locale, "")
    cached_html = await page_cache.get(cache_key)
    if cached_html is not None:
        return HTMLResponse(content=cached_html, headers={"X-Cache": "HIT"})

    page = await get_published_page_by_slug(db, slug="", locale=locale)
    if page is None:
        return _render_not_found(request, locale=locale)

    html = await _render_published_page(request, db, page)
    await page_cache.set(cache_key, html)
    return HTMLResponse(content=html, headers={"X-Cache": "MISS"})


@router.get("/{full_path:path}", response_class=HTMLResponse)
async def landing_page(
    full_path: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    # Enforce canonical URL without trailing slash (SPEC-003)
    if full_path.endswith("/") and len(full_path) > 1:
        clean_target = "/" + full_path.rstrip("/")
        return RedirectResponse(url=clean_target, status_code=301)

    locale = settings.default_locale
    slug = full_path.strip("/")
    if slug.startswith("en/"):
        locale = "en"
        slug = slug[3:]
    elif slug == "en":
        locale = "en"
        slug = ""

    cache_key = page_cache.page_key(locale, slug)
    cached_html = await page_cache.get(cache_key)
    if cached_html is not None:
        return HTMLResponse(content=cached_html, headers={"X-Cache": "HIT"})

    page = await get_published_page_by_slug(db, slug=slug, locale=locale)
    if page is not None:
        html = await _render_published_page(request, db, page)
        await page_cache.set(cache_key, html)
        return HTMLResponse(content=html, headers={"X-Cache": "MISS"})

    redirect = await get_active_redirect(db, "/" + full_path.strip("/"))
    if redirect is not None:
        return RedirectResponse(url=redirect.to_path, status_code=redirect.status_code)

    return _render_not_found(request, locale=locale)
