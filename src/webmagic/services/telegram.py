import html
import logging

import httpx

from webmagic.core.config import settings
from webmagic.domain.models import AuditRun, Lead

logger = logging.getLogger(__name__)


def format_lead_telegram_message(lead: Lead, audit_run: AuditRun | None = None) -> str:
    esc = html.escape
    lines = [
        "<b>Нова заявка WebMagic</b>",
        f"<b>Клієнт:</b> {esc(lead.client_name)}",
        f"<b>Контакт:</b> {esc(lead.contact)} ({esc(lead.contact_channel)})",
    ]
    if lead.source_slug is not None:
        slug_label = f"/{lead.source_slug}" if lead.source_slug else "/"
        lines.append(f"<b>Сторінка:</b> <code>{esc(slug_label)}</code>")
    if lead.selected_package:
        lines.append(f"<b>Пакет:</b> {esc(lead.selected_package)}")
    if lead.site_url:
        lines.append(f"<b>Сайт:</b> {esc(lead.site_url)}")
    if audit_run is not None and audit_run.health_score is not None:
        lines.append(
            f"<b>Експрес-аудит:</b> {audit_run.health_score}/100 "
            f"(TTFB: {audit_run.ttfb_ms or '—'} мс)"
        )
    if lead.problem_description:
        lines.append(f"<b>Опис:</b> {esc(lead.problem_description)}")
    entry_cta = (lead.utm_json or {}).get("entry_cta")
    if entry_cta:
        lines.append(f"<b>Кнопка:</b> {esc(entry_cta)}")
    if lead.utm_json:
        utm_parts = [f"{k}={v}" for k, v in lead.utm_json.items() if v and k != "entry_cta"]
        if utm_parts:
            lines.append(f"<b>UTM:</b> <code>{esc(', '.join(utm_parts))}</code>")
    return "\n".join(lines)


class TelegramNotifier:
    """Sends lead alerts via Telegram Bot API with 1 automatic retry."""

    async def notify_new_lead(
        self,
        lead: Lead,
        audit_run: AuditRun | None = None,
    ) -> bool:
        token = settings.telegram_bot_token.get_secret_value().strip()
        chat_id = settings.telegram_chat_id.strip()
        if not token or not chat_id:
            logger.info("Telegram credentials not configured; skipping lead alert id=%s", lead.id)
            return False

        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": format_lead_telegram_message(lead, audit_run),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }

        async with httpx.AsyncClient(timeout=5.0) as client:
            for attempt in range(2):
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        return True
                    logger.warning(
                        "Telegram API returned %s on attempt %d: %s",
                        resp.status_code,
                        attempt + 1,
                        resp.text[:200],
                    )
                except httpx.HTTPError as exc:
                    logger.warning("Telegram send attempt %d failed: %s", attempt + 1, exc)
        return False


telegram_notifier = TelegramNotifier()
