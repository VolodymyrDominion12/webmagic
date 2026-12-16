import json
import uuid
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.security import (
    SESSION_COOKIE_NAME,
    AdminSessionData,
    admin_session_store,
    verify_csrf_token,
)
from webmagic.domain.blocks import BLOCK_REGISTRY
from webmagic.domain.schemas import PageCreateSchema
from webmagic.services import admin as admin_service
from webmagic.services.ai_draft import AiDraftError, AiDraftRequest, generate_landing_draft
from webmagic.services.lead_export import build_leads_csv, leads_csv_filename
from webmagic.services.media import MediaValidationError, save_optimized_webp
from webmagic.web.public import _render_published_page
from webmagic.web.templating import UPLOADS_DIR, templates

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminAuthRedirect(Exception):
    """Raised internally when a browser session needs to be redirected to /admin/login."""


def _is_htmx_or_json(request: Request) -> bool:
    if request.headers.get("hx-request", "").lower() == "true":
        return True
    accept = request.headers.get("accept", "")
    return "application/json" in accept and "text/html" not in accept


async def require_admin(request: Request) -> AdminSessionData:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    session = await admin_session_store.get(token)
    if session is None:
        if _is_htmx_or_json(request):
            raise HTTPException(status_code=401, detail="Authentication required")
        raise AdminAuthRedirect()
    return session


async def _assert_csrf(request: Request, session: AdminSessionData, form_token: str | None) -> None:
    provided = form_token or request.headers.get("x-csrf-token")
    if not verify_csrf_token(session.csrf_token, provided):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def _safe_redirect_target(raw: str | None, default: str) -> str:
    """Allow only local absolute paths, preventing open redirects."""
    if not raw:
        return default
    candidate = raw.strip()
    if (
        candidate.startswith("/")
        and not candidate.startswith("//")
        and "\\" not in candidate
        and not any(ord(ch) < 32 for ch in candidate)
    ):
        return candidate
    return default


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _base_context(request: Request, session: AdminSessionData, active_nav: str) -> dict[str, Any]:
    return {
        "request": request,
        "admin": session,
        "csrf_token": session.csrf_token,
        "active_nav": active_nav,
        "site_name": settings.app_name,
        "block_registry": BLOCK_REGISTRY,
    }


def _parse_optional_json(raw: str | None) -> dict[str, Any] | None:
    if raw is None or not raw.strip():
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("JSON має бути об'єктом {...}.")
    return parsed


def _parse_page_form(
    slug: str,
    locale: str,
    page_type: str,
    category: str | None,
    status: str,
    internal_title: str,
    h1: str,
    seo_title: str,
    seo_description: str,
    seo_robots: str,
    canonical_url: str | None,
    og_image_url: str | None,
    sitemap_priority: str,
    schema_service_json: str | None,
) -> PageCreateSchema:
    try:
        priority_val = Decimal(sitemap_priority.strip() or "0.8")
    except InvalidOperation as exc:
        raise ValueError("Некоректне значення sitemap_priority (очікується 0.1–1.0).") from exc

    parsed_schema = _parse_optional_json(schema_service_json)
    return PageCreateSchema(
        slug=slug.strip(),
        locale=locale.strip(),  # type: ignore[arg-type]
        page_type=page_type.strip(),  # type: ignore[arg-type]
        category=category.strip() if category and category.strip() else None,
        status=status.strip(),  # type: ignore[arg-type]
        internal_title=internal_title,
        h1=h1,
        seo_title=seo_title,
        seo_description=seo_description,
        seo_robots=seo_robots.strip() or "index,follow",
        canonical_url=canonical_url.strip() if canonical_url and canonical_url.strip() else None,
        og_image_url=og_image_url.strip() if og_image_url and og_image_url.strip() else None,
        sitemap_priority=priority_val,
        schema_service_json=parsed_schema,
    )


# --- Authentication ---


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request) -> Response:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if await admin_session_store.get(token) is not None:
        return RedirectResponse(url="/admin/", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="admin/login.html",
        context={"site_name": settings.app_name, "error": None},
    )


@router.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
) -> Response:
    ip = _client_ip(request)
    if await admin_session_store.is_login_rate_limited(ip):
        return templates.TemplateResponse(
            request=request,
            name="admin/login.html",
            context={
                "site_name": settings.app_name,
                "error": "Забагато невдалих спроб входу. Спробуйте через 15 хвилин.",
            },
            status_code=429,
        )

    user = await admin_service.authenticate_admin(db, email=email, plain_password=password)
    if user is None:
        await admin_session_store.record_failed_login(ip)
        return templates.TemplateResponse(
            request=request,
            name="admin/login.html",
            context={
                "site_name": settings.app_name,
                "error": "Невірний email або пароль.",
            },
            status_code=401,
        )

    await admin_session_store.clear_failed_logins(ip)
    token, _ = await admin_session_store.create(str(user.id), user.email)
    response = RedirectResponse(url="/admin/", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.admin_session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )
    return response


@router.post("/logout")
async def logout(
    request: Request,
    session: Annotated[AdminSessionData, Depends(require_admin)],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    await admin_session_store.delete(request.cookies.get(SESSION_COOKIE_NAME))
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response


# --- Dashboard ---


@router.get("/", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    stats = await admin_service.get_dashboard_stats(db)
    recent_pages = (await admin_service.list_all_pages(db))[:5]
    ctx = _base_context(request, session, active_nav="dashboard")
    ctx.update({"stats": stats, "recent_pages": recent_pages})
    return templates.TemplateResponse(request=request, name="admin/dashboard.html", context=ctx)


# --- Pages CRUD & Clone ---


@router.get("/pages", response_class=HTMLResponse)
async def pages_list(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    pages = await admin_service.list_all_pages(db)
    ctx = _base_context(request, session, active_nav="pages")
    ctx.update({"pages": pages, "error": None})
    return templates.TemplateResponse(request=request, name="admin/pages_list.html", context=ctx)


@router.post("/pages", response_class=HTMLResponse)
async def pages_create(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    slug: Annotated[str, Form()],
    internal_title: Annotated[str, Form()],
    h1: Annotated[str, Form()],
    seo_title: Annotated[str, Form()],
    seo_description: Annotated[str, Form()],
    locale: Annotated[str, Form()] = "uk",
    page_type: Annotated[str, Form()] = "landing",
    category: Annotated[str | None, Form()] = None,
    status: Annotated[str, Form()] = "draft",
    seo_robots: Annotated[str, Form()] = "index,follow",
    canonical_url: Annotated[str | None, Form()] = None,
    og_image_url: Annotated[str | None, Form()] = None,
    sitemap_priority: Annotated[str, Form()] = "0.8",
    schema_service_json: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    try:
        data = _parse_page_form(
            slug=slug,
            locale=locale,
            page_type=page_type,
            category=category,
            status=status,
            internal_title=internal_title,
            h1=h1,
            seo_title=seo_title,
            seo_description=seo_description,
            seo_robots=seo_robots,
            canonical_url=canonical_url,
            og_image_url=og_image_url,
            sitemap_priority=sitemap_priority,
            schema_service_json=schema_service_json,
        )
        created = await admin_service.create_page(db, data)
        return RedirectResponse(url=f"/admin/pages/{created.id}", status_code=303)
    except (ValidationError, ValueError, admin_service.AdminServiceError) as exc:
        pages = await admin_service.list_all_pages(db)
        ctx = _base_context(request, session, active_nav="pages")
        ctx.update({"pages": pages, "error": str(exc)})
        return templates.TemplateResponse(
            request=request,
            name="admin/pages_list.html",
            context=ctx,
            status_code=422,
        )


@router.post("/pages/{page_id}/clone")
async def pages_clone(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    source = await admin_service.get_page_with_blocks(db, page_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Page not found")
    cloned = await admin_service.clone_page(db, source)
    return RedirectResponse(url=f"/admin/pages/{cloned.id}", status_code=303)


async def _render_page_editor(
    request: Request,
    db: AsyncSession,
    session: AdminSessionData,
    page_id: uuid.UUID,
    error: str | None = None,
    notice: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    components = await admin_service.list_reusable_components(db)
    checklist = admin_service.evaluate_seo_checklist(page)
    ordered_blocks = sorted(page.blocks, key=lambda b: b.sort_order)
    ctx = _base_context(request, session, active_nav="pages")
    ctx.update(
        {
            "page": page,
            "blocks": ordered_blocks,
            "components": components,
            "seo_checklist": checklist,
            "error": error,
            "notice": notice,
        }
    )
    return templates.TemplateResponse(
        request=request,
        name="admin/page_edit.html",
        context=ctx,
        status_code=status_code,
    )


async def _render_block_list_partial(
    request: Request,
    db: AsyncSession,
    session: AdminSessionData,
    page_id: uuid.UUID,
    block_error: str | None = None,
    block_notice: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    components = await admin_service.list_reusable_components(db)
    ordered_blocks = sorted(page.blocks, key=lambda b: b.sort_order)
    ctx = _base_context(request, session, active_nav="pages")
    ctx.update(
        {
            "page": page,
            "blocks": ordered_blocks,
            "components": components,
            "block_error": block_error,
            "block_notice": block_notice,
        }
    )
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/block_list.html",
        context=ctx,
        status_code=status_code,
    )


@router.get("/pages/{page_id}", response_class=HTMLResponse)
async def page_edit_get(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    return await _render_page_editor(request, db, session, page_id)


@router.post("/pages/{page_id}", response_class=HTMLResponse)
async def page_edit_post(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    slug: Annotated[str, Form()],
    internal_title: Annotated[str, Form()],
    h1: Annotated[str, Form()],
    seo_title: Annotated[str, Form()],
    seo_description: Annotated[str, Form()],
    locale: Annotated[str, Form()] = "uk",
    page_type: Annotated[str, Form()] = "landing",
    category: Annotated[str | None, Form()] = None,
    status: Annotated[str, Form()] = "draft",
    seo_robots: Annotated[str, Form()] = "index,follow",
    canonical_url: Annotated[str | None, Form()] = None,
    og_image_url: Annotated[str | None, Form()] = None,
    sitemap_priority: Annotated[str, Form()] = "0.8",
    schema_service_json: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")

    try:
        data = _parse_page_form(
            slug=slug,
            locale=locale,
            page_type=page_type,
            category=category,
            status=status,
            internal_title=internal_title,
            h1=h1,
            seo_title=seo_title,
            seo_description=seo_description,
            seo_robots=seo_robots,
            canonical_url=canonical_url,
            og_image_url=og_image_url,
            sitemap_priority=sitemap_priority,
            schema_service_json=schema_service_json,
        )
        await admin_service.update_page(db, page, data)
        return await _render_page_editor(
            request, db, session, page_id, notice="Зміни збережено, кеш сторінки оновлено."
        )
    except (ValidationError, ValueError, admin_service.AdminServiceError) as exc:
        return await _render_page_editor(
            request, db, session, page_id, error=str(exc), status_code=422
        )


@router.post("/pages/{page_id}/delete")
async def page_delete(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    await admin_service.delete_page(db, page)
    return RedirectResponse(url="/admin/pages", status_code=303)


# --- Page Blocks (HTMX + Progressive Form Fallback) ---


@router.post("/pages/{page_id}/blocks", response_class=HTMLResponse)
async def block_add(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    block_type: Annotated[str, Form()] = "hero",
    reusable_component_id: Annotated[str | None, Form()] = None,
    anchor_id: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")

    comp_uuid = (
        uuid.UUID(reusable_component_id)
        if reusable_component_id and reusable_component_id.strip()
        else None
    )
    try:
        await admin_service.add_block_to_page(
            db,
            page=page,
            block_type=block_type,
            reusable_component_id=comp_uuid,
            anchor_id=anchor_id,
        )
        if request.headers.get("hx-request", "").lower() == "true":
            return await _render_block_list_partial(
                request, db, session, page_id, block_notice="Блок додано."
            )
        return RedirectResponse(url=f"/admin/pages/{page_id}", status_code=303)
    except (ValidationError, ValueError, admin_service.AdminServiceError) as exc:
        if request.headers.get("hx-request", "").lower() == "true":
            return await _render_block_list_partial(
                request, db, session, page_id, block_error=str(exc), status_code=422
            )
        return await _render_page_editor(
            request, db, session, page_id, error=str(exc), status_code=422
        )


async def _handle_block_update(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: AsyncSession,
    session: AdminSessionData,
    content_json: str | None,
    anchor_id: str | None,
    is_visible: str | None,
    reusable_component_id: str | None,
    csrf_token: str | None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    block = next((b for b in page.blocks if b.id == block_id), None)
    if block is None:
        raise HTTPException(status_code=404, detail="Block not found")

    comp_uuid = (
        uuid.UUID(reusable_component_id)
        if reusable_component_id and reusable_component_id.strip()
        else None
    )
    visible_flag = (is_visible or "").lower() in {"1", "true", "on", "yes"}

    try:
        parsed_json = None if comp_uuid is not None else _parse_optional_json(content_json)
        await admin_service.update_block(
            db,
            page=page,
            block=block,
            content_json=parsed_json,
            anchor_id=anchor_id,
            is_visible=visible_flag,
            reusable_component_id=comp_uuid,
        )
        if request.headers.get("hx-request", "").lower() == "true":
            return await _render_block_list_partial(
                request, db, session, page_id, block_notice="Блок оновлено, кеш скинуто."
            )
        return RedirectResponse(url=f"/admin/pages/{page_id}", status_code=303)
    except (
        ValidationError,
        ValueError,
        json.JSONDecodeError,
        admin_service.AdminServiceError,
    ) as exc:
        if request.headers.get("hx-request", "").lower() == "true":
            return await _render_block_list_partial(
                request, db, session, page_id, block_error=str(exc), status_code=422
            )
        return await _render_page_editor(
            request, db, session, page_id, error=str(exc), status_code=422
        )


@router.post("/pages/{page_id}/blocks/reorder", response_class=HTMLResponse)
async def blocks_reorder(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    block_ids: Annotated[str | None, Form()] = None,
    block_id: Annotated[str | None, Form()] = None,
    direction: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")

    try:
        if block_ids and block_ids.strip():
            ordered = [uuid.UUID(part.strip()) for part in block_ids.split(",") if part.strip()]
            await admin_service.reorder_blocks(db, page, ordered)
        elif block_id and direction in {"up", "down"}:
            await admin_service.move_block(db, page, uuid.UUID(block_id), direction)
        else:
            raise admin_service.AdminServiceError("Передайте block_ids або block_id + direction.")
    except (ValueError, admin_service.AdminServiceError) as exc:
        if request.headers.get("hx-request", "").lower() == "true":
            return await _render_block_list_partial(
                request, db, session, page_id, block_error=str(exc), status_code=422
            )
        return await _render_page_editor(
            request, db, session, page_id, error=str(exc), status_code=422
        )

    if request.headers.get("hx-request", "").lower() == "true":
        return await _render_block_list_partial(
            request, db, session, page_id, block_notice="Порядок блоків оновлено."
        )
    return RedirectResponse(url=f"/admin/pages/{page_id}", status_code=303)


@router.put("/pages/{page_id}/blocks/{block_id}", response_class=HTMLResponse)
async def block_update_put(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    content_json: Annotated[str | None, Form()] = None,
    anchor_id: Annotated[str | None, Form()] = None,
    is_visible: Annotated[str | None, Form()] = None,
    reusable_component_id: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    return await _handle_block_update(
        page_id,
        block_id,
        request,
        db,
        session,
        content_json,
        anchor_id,
        is_visible,
        reusable_component_id,
        csrf_token,
    )


@router.post("/pages/{page_id}/blocks/{block_id}", response_class=HTMLResponse)
async def block_update_post(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    content_json: Annotated[str | None, Form()] = None,
    anchor_id: Annotated[str | None, Form()] = None,
    is_visible: Annotated[str | None, Form()] = None,
    reusable_component_id: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    return await _handle_block_update(
        page_id,
        block_id,
        request,
        db,
        session,
        content_json,
        anchor_id,
        is_visible,
        reusable_component_id,
        csrf_token,
    )


async def _handle_block_delete(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: AsyncSession,
    session: AdminSessionData,
    csrf_token: str | None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    block = next((b for b in page.blocks if b.id == block_id), None)
    if block is None:
        raise HTTPException(status_code=404, detail="Block not found")
    await admin_service.delete_block(db, page, block)
    if request.headers.get("hx-request", "").lower() == "true":
        return await _render_block_list_partial(
            request, db, session, page_id, block_notice="Блок видалено."
        )
    return RedirectResponse(url=f"/admin/pages/{page_id}", status_code=303)


@router.delete("/pages/{page_id}/blocks/{block_id}", response_class=HTMLResponse)
async def block_delete_http(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> Response:
    return await _handle_block_delete(page_id, block_id, request, db, session, csrf_token=None)


@router.post("/pages/{page_id}/blocks/{block_id}/delete", response_class=HTMLResponse)
async def block_delete_post(
    page_id: uuid.UUID,
    block_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    return await _handle_block_delete(page_id, block_id, request, db, session, csrf_token)


# --- Live Preview (SPEC-003 AC-5: always noindex) ---


@router.get("/preview/{page_id}", response_class=HTMLResponse)
async def page_preview(
    page_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    _session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    page = await admin_service.get_page_with_blocks(db, page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    html = await _render_published_page(request, db, page, is_preview=True)
    return HTMLResponse(
        content=html,
        headers={
            "X-Robots-Tag": "noindex, nofollow",
            "Cache-Control": "no-store",
        },
    )


# --- Media Upload (WebP Optimization) ---


@router.post("/media/upload")
async def media_upload(
    request: Request,
    session: Annotated[AdminSessionData, Depends(require_admin)],
    file: Annotated[UploadFile, File()],
    csrf_token: Annotated[str | None, Form()] = None,
) -> JSONResponse:
    await _assert_csrf(request, session, csrf_token)
    raw = await file.read()
    try:
        saved = save_optimized_webp(raw, UPLOADS_DIR)
    except MediaValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JSONResponse(
        {
            "url": saved.url,
            "filename": saved.filename,
            "width": saved.width,
            "height": saved.height,
            "size_bytes": saved.size_bytes,
        }
    )


# --- Reusable Components ---


@router.get("/components", response_class=HTMLResponse)
async def components_list(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    components = await admin_service.list_reusable_components(db)
    ctx = _base_context(request, session, active_nav="components")
    ctx.update({"components": components, "error": None, "notice": None})
    return templates.TemplateResponse(request=request, name="admin/components.html", context=ctx)


@router.post("/components", response_class=HTMLResponse)
async def components_upsert(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    key: Annotated[str, Form()],
    title: Annotated[str, Form()],
    block_type: Annotated[str, Form()],
    content_json: Annotated[str, Form()],
    component_id: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    await _assert_csrf(request, session, csrf_token)
    comp_uuid = uuid.UUID(component_id) if component_id and component_id.strip() else None
    error: str | None = None
    notice: str | None = None
    status_code = 200
    try:
        parsed = _parse_optional_json(content_json)
        if parsed is None:
            raise ValueError("JSON контенту не може бути порожнім.")
        await admin_service.upsert_reusable_component(
            db,
            key=key,
            title=title,
            block_type=block_type,
            content_json=parsed,
            component_id=comp_uuid,
        )
        notice = "Компонент збережено, кеш пов'язаних сторінок оновлено."
    except (
        ValidationError,
        ValueError,
        json.JSONDecodeError,
        admin_service.AdminServiceError,
    ) as exc:
        error = str(exc)
        status_code = 422

    components = await admin_service.list_reusable_components(db)
    ctx = _base_context(request, session, active_nav="components")
    ctx.update({"components": components, "error": error, "notice": notice})
    return templates.TemplateResponse(
        request=request,
        name="admin/components.html",
        context=ctx,
        status_code=status_code,
    )


# --- Redirects ---


@router.get("/redirects", response_class=HTMLResponse)
async def redirects_list(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    redirects = await admin_service.list_redirects(db)
    ctx = _base_context(request, session, active_nav="redirects")
    ctx.update({"redirects": redirects, "error": None, "notice": None})
    return templates.TemplateResponse(request=request, name="admin/redirects.html", context=ctx)


@router.post("/redirects", response_class=HTMLResponse)
async def redirects_create(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    from_path: Annotated[str, Form()],
    to_path: Annotated[str, Form()],
    status_code_val: Annotated[int, Form(alias="status_code")] = 301,
    csrf_token: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    await _assert_csrf(request, session, csrf_token)
    error: str | None = None
    notice: str | None = None
    http_status = 200
    try:
        await admin_service.create_redirect(db, from_path, to_path, status_code=status_code_val)
        notice = "Редирект додано."
    except admin_service.AdminServiceError as exc:
        error = str(exc)
        http_status = 422

    redirects = await admin_service.list_redirects(db)
    ctx = _base_context(request, session, active_nav="redirects")
    ctx.update({"redirects": redirects, "error": error, "notice": notice})
    return templates.TemplateResponse(
        request=request,
        name="admin/redirects.html",
        context=ctx,
        status_code=http_status,
    )


@router.post("/redirects/{redirect_id}/delete")
async def redirects_delete(
    redirect_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    await admin_service.delete_redirect(db, redirect_id)
    return RedirectResponse(url="/admin/redirects", status_code=303)


# --- Leads ---


def _lead_query_params(status_filter: str | None, search: str | None) -> dict[str, str]:
    params: dict[str, str] = {}
    if status_filter:
        params["status"] = status_filter
    if search:
        params["q"] = search
    return params


@router.get("/leads", response_class=HTMLResponse)
async def leads_list(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(alias="q", max_length=120)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
) -> HTMLResponse:
    clean_search = search.strip() if search and search.strip() else None
    lead_page = await admin_service.list_leads_page(
        db,
        status_filter=status_filter,
        search=clean_search,
        page=page,
    )
    base_query = urlencode(_lead_query_params(status_filter, clean_search))
    ctx = _base_context(request, session, active_nav="leads")
    ctx.update(
        {
            "leads": lead_page.items,
            "lead_page": lead_page,
            "status_filter": status_filter,
            "search": clean_search,
            "base_query": base_query,
            "export_url": "/admin/leads/export.csv" + (f"?{base_query}" if base_query else ""),
            "valid_statuses": sorted(admin_service.VALID_LEAD_STATUSES),
            "status_labels": admin_service.LEAD_STATUS_LABELS,
        }
    )
    return templates.TemplateResponse(request=request, name="admin/leads.html", context=ctx)


@router.get("/leads/export.csv")
async def leads_export(
    db: Annotated[AsyncSession, Depends(get_db)],
    _session: Annotated[AdminSessionData, Depends(require_admin)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(alias="q", max_length=120)] = None,
) -> Response:
    clean_search = search.strip() if search and search.strip() else None
    leads = await admin_service.list_leads(
        db,
        status_filter=status_filter,
        search=clean_search,
    )
    csv_body = "\ufeff" + build_leads_csv(leads)
    return Response(
        content=csv_body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{leads_csv_filename()}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/leads/{lead_id}", response_class=HTMLResponse)
async def lead_detail(
    lead_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    lead = await admin_service.get_lead_with_details(db, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Лід не знайдено.")
    ctx = _base_context(request, session, active_nav="leads")
    ctx.update(
        {
            "lead": lead,
            "valid_statuses": sorted(admin_service.VALID_LEAD_STATUSES),
            "status_labels": admin_service.LEAD_STATUS_LABELS,
            "note_max_length": admin_service.LEAD_NOTE_MAX_LENGTH,
        }
    )
    return templates.TemplateResponse(request=request, name="admin/lead_detail.html", context=ctx)


@router.post("/leads/{lead_id}/notes")
async def lead_add_note(
    lead_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    body: Annotated[str, Form()],
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    try:
        activity = await admin_service.add_lead_note(
            db,
            lead_id=lead_id,
            body=body,
            author_email=session.email,
        )
    except admin_service.AdminServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if _is_htmx_or_json(request):
        return JSONResponse({"id": str(activity.id), "kind": activity.kind})
    return RedirectResponse(url=f"/admin/leads/{lead_id}", status_code=303)


@router.patch("/leads/{lead_id}")
@router.post("/leads/{lead_id}/status")
async def leads_update_status(
    lead_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    new_status: Annotated[str, Form(alias="status")],
    csrf_token: Annotated[str | None, Form()] = None,
    redirect_to: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    try:
        lead = await admin_service.update_lead_status(
            db,
            lead_id,
            new_status,
            author_email=session.email,
        )
    except admin_service.AdminServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if _is_htmx_or_json(request):
        return JSONResponse({"id": str(lead.id), "status": lead.status})
    return RedirectResponse(
        url=_safe_redirect_target(redirect_to, "/admin/leads"),
        status_code=303,
    )


# --- AI Draft Generator (Phase 4 / SPEC-006) ---


@router.get("/ai", response_class=HTMLResponse)
async def ai_generator_form(
    request: Request,
    session: Annotated[AdminSessionData, Depends(require_admin)],
) -> HTMLResponse:
    ctx = _base_context(request, session, active_nav="ai")
    ctx.update(
        {
            "ai_provider": settings.ai_provider,
            "ai_model": settings.ai_model,
            "has_api_key": bool(settings.ai_api_key.get_secret_value().strip()),
            "error": None,
            "form_data": None,
        }
    )
    return templates.TemplateResponse(request=request, name="admin/ai_generator.html", context=ctx)


@router.post("/ai/generate-draft", response_class=HTMLResponse)
async def ai_generate_draft_submit(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session: Annotated[AdminSessionData, Depends(require_admin)],
    business_pain: Annotated[str, Form()],
    target_audience: Annotated[str, Form()],
    seo_keywords: Annotated[str, Form()] = "",
    price_hint: Annotated[str, Form()] = "від 2 500 грн",
    category: Annotated[str, Form()] = "dev",
    locale: Annotated[str, Form()] = "uk",
    desired_slug: Annotated[str | None, Form()] = None,
    use_local_template: Annotated[str | None, Form()] = None,
    csrf_token: Annotated[str | None, Form()] = None,
) -> Response:
    await _assert_csrf(request, session, csrf_token)
    keywords_list = [kw.strip() for kw in seo_keywords.split(",") if kw.strip()]
    use_local = (use_local_template or "").lower() in {"1", "true", "on", "yes"}

    try:
        draft_req = AiDraftRequest(
            business_pain=business_pain,
            target_audience=target_audience,
            seo_keywords=keywords_list,
            price_hint=price_hint.strip() or "від 2 500 грн",
            category=category.strip(),  # type: ignore[arg-type]
            locale=locale.strip(),  # type: ignore[arg-type]
            desired_slug=desired_slug,
            use_local_template=use_local,
        )
        page = await generate_landing_draft(db, draft_req)
        return RedirectResponse(url=f"/admin/pages/{page.id}", status_code=303)
    except (ValidationError, AiDraftError) as exc:
        ctx = _base_context(request, session, active_nav="ai")
        ctx.update(
            {
                "ai_provider": settings.ai_provider,
                "ai_model": settings.ai_model,
                "has_api_key": bool(settings.ai_api_key.get_secret_value().strip()),
                "error": str(exc),
                "form_data": {
                    "business_pain": business_pain,
                    "target_audience": target_audience,
                    "seo_keywords": seo_keywords,
                    "price_hint": price_hint,
                    "category": category,
                    "desired_slug": desired_slug or "",
                    "use_local_template": use_local,
                },
            }
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/ai_generator.html",
            context=ctx,
            status_code=422,
        )
