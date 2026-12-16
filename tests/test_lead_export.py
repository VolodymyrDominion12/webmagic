import csv
import io
import json
import uuid
from datetime import UTC, datetime

from webmagic.domain.models import AuditRun, Lead
from webmagic.services.lead_export import CSV_HEADERS, build_leads_csv, leads_csv_filename


def _make_lead(
    *,
    client_name: str,
    contact: str,
    problem_description: str | None = None,
    site_url: str | None = None,
    health_score: int | None = None,
) -> Lead:
    lead = Lead(
        id=uuid.uuid4(),
        client_name=client_name,
        contact=contact,
        contact_channel="telegram",
        site_url=site_url,
        source_slug="audit-sajtu",
        selected_package="Базовий",
        problem_description=problem_description,
        status="new",
        utm_json={"entry_cta": "hero · Перевірити", "utm_source": "google"},
        created_at=datetime(2026, 12, 16, 10, 30, tzinfo=UTC),
        telegram_notified_at=None,
    )
    if health_score is not None:
        lead.audit_run = AuditRun(
            id=uuid.uuid4(),
            target_url="https://client.example/",
            http_status=200,
            ttfb_ms=321,
            health_score=health_score,
            checks_json={},
            client_ip_hash="a" * 64,
        )
    return lead


def test_build_leads_csv_neutralises_formulas_and_preserves_text() -> None:
    lead = _make_lead(
        client_name='=HYPERLINK("http://evil.example")',
        contact="+380501112233",
        problem_description="Перший рядок\nДругий рядок",
        site_url="https://client.example/",
        health_score=87,
    )
    dangerous = _make_lead(
        client_name="@admin",
        contact="-cmd|' /C calc'!A0",
        problem_description="\t=1+1",
        site_url="=1+1",
    )

    csv_text = build_leads_csv([lead, dangerous])
    rows = list(csv.reader(io.StringIO(csv_text)))

    assert rows[0] == CSV_HEADERS
    assert len(rows) == 3
    assert all(len(row) == len(CSV_HEADERS) for row in rows)

    first = rows[1]
    assert first[2] == '\'=HYPERLINK("http://evil.example")'
    assert first[3] == "'+380501112233"
    assert first[8] == "Перший рядок\nДругий рядок"
    assert json.loads(first[10]) == {
        "entry_cta": "hero · Перевірити",
        "utm_source": "google",
    }
    assert first[11] == "87"
    assert first[0] == "2026-12-16T10:30:00+00:00"

    second = rows[2]
    assert second[2] == "'@admin"
    assert second[3] == "'-cmd|' /C calc'!A0"
    assert second[5] == "'=1+1"
    assert second[8] == "'\t=1+1"
    assert second[11] == ""


def test_build_leads_csv_empty_and_filename() -> None:
    rows = list(csv.reader(io.StringIO(build_leads_csv([]))))
    assert rows == [CSV_HEADERS]
    assert leads_csv_filename(datetime(2026, 12, 16, 10, 30, tzinfo=UTC)) == (
        "webmagic-leads-20261216-1030.csv"
    )
