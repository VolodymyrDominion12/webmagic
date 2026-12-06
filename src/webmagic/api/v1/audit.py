from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.ratelimit import rate_limiter
from webmagic.domain.schemas import AuditQuickRequest, AuditQuickResponse
from webmagic.services.url_checker import AuditFetchError, UnsafeUrlError, run_quick_audit
from webmagic.web.templating import templates

router = APIRouter(prefix="/api/v1/audit", tags=["audit-api"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request", "").lower() == "true"


async def _parse_audit_request(request: Request) -> AuditQuickRequest:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        body = await request.json()
        return AuditQuickRequest.model_validate(body)
    form = await request.form()
    raw_url = str(form.get("url", "")).strip()
    return AuditQuickRequest(url=raw_url)


@router.post("/quick", response_model=AuditQuickResponse)
async def quick_audit_endpoint(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    ip = _client_ip(request)
    allowed = await rate_limiter.allow(
        scope="audit",
        ip_address=ip,
        max_requests=settings.audit_rate_limit_max,
        window_seconds=settings.audit_rate_limit_window_seconds,
    )
    if not allowed:
        msg = (
            "Досягнуто ліміту безкоштовних експрес-перевірок (5 за 15 хв). Спробуйте трохи пізніше."
        )
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fff7ed;border-color:#fdba74;'
                    f'color:#9a3412;">{msg}</div>'
                ),
                status_code=429,
            )
        raise HTTPException(status_code=429, detail=msg)

    try:
        req = await _parse_audit_request(request)
    except (ValidationError, ValueError) as exc:
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fef2f2;border-color:#fecaca;'
                    'color:#991b1b;">Вкажіть, будь ласка, коректну адресу сайту.</div>'
                ),
                status_code=422,
            )
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        result = await run_quick_audit(db, raw_url=req.url, client_ip=ip)
    except UnsafeUrlError as exc:
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fef2f2;border-color:#fecaca;'
                    f'color:#991b1b;">{exc}</div>'
                ),
                status_code=422,
            )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AuditFetchError as exc:
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fff7ed;border-color:#fdba74;'
                    f'color:#9a3412;">{exc}</div>'
                ),
                status_code=502,
            )
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if _is_htmx(request):
        return templates.TemplateResponse(
            request=request,
            name="partials/audit_result.html",
            context={"audit": result},
        )

    return JSONResponse(content=result.model_dump(mode="json"))
