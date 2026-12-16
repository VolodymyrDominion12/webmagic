import csv
import io
import json
from datetime import UTC, datetime

from webmagic.domain.models import Lead

CSV_HEADERS = [
    "created_at",
    "status",
    "client_name",
    "contact",
    "contact_channel",
    "site_url",
    "source_slug",
    "selected_package",
    "problem_description",
    "entry_cta",
    "utm_json",
    "audit_health_score",
    "telegram_notified_at",
]

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _safe_cell(value: object) -> str:
    """Return a CSV-safe string, neutralising spreadsheet formula injection."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def _iso(value: datetime | None) -> str:
    return value.isoformat() if value is not None else ""


def build_leads_csv(leads: list[Lead]) -> str:
    """Serialize leads to RFC 4180 CSV (without the UTF-8 BOM)."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(CSV_HEADERS)

    for lead in leads:
        utm = lead.utm_json or {}
        audit = lead.audit_run
        row = [
            _iso(lead.created_at),
            lead.status,
            lead.client_name,
            lead.contact,
            lead.contact_channel,
            lead.site_url,
            lead.source_slug,
            lead.selected_package,
            lead.problem_description,
            utm.get("entry_cta"),
            json.dumps(utm, ensure_ascii=False, sort_keys=True),
            audit.health_score if audit is not None else None,
            _iso(lead.telegram_notified_at),
        ]
        writer.writerow([_safe_cell(cell) for cell in row])

    return output.getvalue()


def leads_csv_filename(moment: datetime | None = None) -> str:
    timestamp = moment or datetime.now(UTC)
    return f"webmagic-leads-{timestamp:%Y%m%d-%H%M}.csv"
