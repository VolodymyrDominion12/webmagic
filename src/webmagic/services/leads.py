from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.domain.models import AuditRun, Lead, Page
from webmagic.domain.schemas import LeadCreateRequest
from webmagic.services.telegram import TelegramNotifier, telegram_notifier


@dataclass(frozen=True)
class LeadCaptureResult:
    saved: bool
    is_honeypot_spam: bool
    lead: Lead | None
    telegram_notified: bool


async def capture_lead(
    db: AsyncSession,
    payload: LeadCreateRequest,
    notifier: TelegramNotifier = telegram_notifier,
) -> LeadCaptureResult:
    # SPEC-004 AC-4 / SPEC-005 AC-4: silent 200 OK if honeypot is filled
    if payload.website_hp and payload.website_hp.strip():
        return LeadCaptureResult(
            saved=False,
            is_honeypot_spam=True,
            lead=None,
            telegram_notified=False,
        )

    source_page_id = None
    clean_slug = payload.source_slug.strip("/") if payload.source_slug is not None else None
    if clean_slug is not None:
        page_stmt = select(Page.id).where(Page.slug == clean_slug).limit(1)
        source_page_id = (await db.execute(page_stmt)).scalar_one_or_none()

    audit_run: AuditRun | None = None
    if payload.audit_run_id is not None:
        audit_run = await db.get(AuditRun, payload.audit_run_id)

    utm_data = {k: v for k, v in payload.utm_json.items() if v}

    lead = Lead(
        source_page_id=source_page_id,
        source_slug=clean_slug,
        client_name=payload.client_name,
        contact=payload.contact,
        contact_channel=payload.contact_channel,
        site_url=payload.site_url,
        problem_description=payload.problem_description,
        selected_package=payload.selected_package,
        audit_run_id=audit_run.id if audit_run is not None else None,
        utm_json=utm_data,
        status="new",
    )
    db.add(lead)
    await db.commit()
    await db.refresh(lead)

    notified = await notifier.notify_new_lead(lead, audit_run)
    if notified:
        lead.telegram_notified_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(lead)

    return LeadCaptureResult(
        saved=True,
        is_honeypot_spam=False,
        lead=lead,
        telegram_notified=notified,
    )
