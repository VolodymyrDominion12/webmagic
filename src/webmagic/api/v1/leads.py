import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.ratelimit import rate_limiter
from webmagic.domain.schemas import LeadCreateRequest, LeadCreateResponse
from webmagic.services.leads import capture_lead
from webmagic.web.templating import templates

ATTRIBUTION_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "referrer", "entry_cta")
ATTRIBUTION_VALUE_MAX_LEN = 300

router = APIRouter(prefix="/api/v1/leads", tags=["leads-api"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request", "").lower() == "true"


async def _parse_lead_payload(request: Request) -> LeadCreateRequest:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        body = await request.json()
        return LeadCreateRequest.model_validate(body)

    form = await request.form()

    def _str_or_none(key: str) -> str | None:
        raw = form.get(key)
        if raw is None:
            return None
        text = str(raw).strip()
        return text if text else None

    # Attribution: UTM tags, referrer and the last CTA clicked before the form ("entry_cta",
    # set client-side by webmagic.js). Stored in utm_json; values are capped for safety.
    utm: dict[str, str] = {}
    for utm_key in ATTRIBUTION_KEYS:
        val = _str_or_none(utm_key)
        if val:
            utm[utm_key] = val[:ATTRIBUTION_VALUE_MAX_LEN]

    audit_raw = _str_or_none("audit_run_id")
    audit_uuid: uuid.UUID | None = None
    if audit_raw:
        try:
            audit_uuid = uuid.UUID(audit_raw)
        except ValueError:
            audit_uuid = None

    raw_data: dict[str, Any] = {
        "client_name": _str_or_none("client_name") or "",
        "contact": _str_or_none("contact") or "",
        "contact_channel": _str_or_none("contact_channel") or "telegram",
        "site_url": _str_or_none("site_url"),
        "problem_description": _str_or_none("problem_description"),
        "selected_package": _str_or_none("selected_package"),
        "source_slug": _str_or_none("source_slug"),
        "audit_run_id": audit_uuid,
        "utm_json": utm,
        "website_hp": _str_or_none("website_hp"),
    }
    return LeadCreateRequest.model_validate(raw_data)


@router.post("", response_model=LeadCreateResponse)
async def create_lead_endpoint(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    ip = _client_ip(request)
    allowed = await rate_limiter.allow(
        scope="leads",
        ip_address=ip,
        max_requests=settings.lead_rate_limit_max,
        window_seconds=settings.lead_rate_limit_window_seconds,
    )
    if not allowed:
        msg = (
            "Забагато заявок за короткий час. Спробуйте через кілька хвилин "
            "або напишіть у Telegram."
        )
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fff7ed;'
                    f'border-color:#fdba74;color:#9a3412;">{msg}</div>'
                ),
                status_code=429,
            )
        raise HTTPException(status_code=429, detail=msg)

    try:
        payload = await _parse_lead_payload(request)
    except (ValidationError, ValueError) as exc:
        if _is_htmx(request):
            return HTMLResponse(
                content=(
                    '<div class="reassurance-box" style="background:#fef2f2;border-color:#fecaca;'
                    "color:#991b1b;\">Перевірте, будь ласка, ім'я та контакт для зв'язку.</div>"
                ),
                status_code=422,
            )
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = await capture_lead(db, payload)
    thanks_message = (
        "Дякую! Заявку отримано. Відповім особисто протягом 1–2 годин у робочий час "
        "зі спокійним планом дій."
    )

    if _is_htmx(request):
        return templates.TemplateResponse(
            request=request,
            name="partials/lead_success.html",
            context={
                "client_name": payload.client_name,
                "message": thanks_message,
                "telegram_url": settings.contact_telegram_url,
            },
        )

    return JSONResponse(
        content=LeadCreateResponse(
            status="ok",
            lead_id=result.lead.id if result.lead is not None else None,
            message=thanks_message,
        ).model_dump(mode="json")
    )
