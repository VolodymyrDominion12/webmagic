import csv
import io
import os
import re
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.redis import page_cache
from webmagic.domain.models import AuditRun, Lead, LeadActivity
from webmagic.main import create_app
from webmagic.services import admin as admin_service
from webmagic.services.seed import seed_database

INTEGRATION_DB_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not INTEGRATION_DB_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL + Redis lead workspace tests.",
)


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML"
    return match.group(1)


@pytest.mark.asyncio
async def test_lead_workspace_notes_status_search_export_and_dashboard() -> None:
    assert INTEGRATION_DB_URL is not None
    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with session_maker() as seed_session:
        await seed_database(seed_session)

    await page_cache.connect()
    await page_cache.invalidate_all_pages()

    unique = uuid.uuid4().hex[:8]
    search_token = f"token-{unique}"
    audit_id = uuid.uuid4()
    lead_id: uuid.UUID | None = None
    other_lead_id: uuid.UUID | None = None

    try:
        async with session_maker() as s:
            s.add(
                AuditRun(
                    id=audit_id,
                    target_url="https://client.example/",
                    http_status=200,
                    ttfb_ms=321,
                    health_score=78,
                    checks_json={
                        "final_url": "https://client.example/",
                        "ssl_ok": True,
                        "ssl_days_left": 45,
                        "missing_security_headers": ["Content-Security-Policy"],
                        "positives": ["Швидка відповідь сервера."],
                        "recommendations": ["Додати CSP."],
                    },
                    client_ip_hash="b" * 64,
                )
            )
            lead = Lead(
                client_name=f"Іван {search_token}",
                contact=f"@ivan_{unique}",
                contact_channel="telegram",
                site_url="https://client.example/",
                source_slug="audit-sajtu",
                selected_package="Базовий",
                problem_description=f"Потрібен аудит. Ключ пошуку: {search_token}",
                utm_json={"entry_cta": "hero · Перевірити", "utm_source": "google"},
                status="new",
                audit_run_id=audit_id,
            )
            other_lead = Lead(
                client_name=f'=HYPERLINK("http://evil.example") {unique}',
                contact=f"@other_{unique}",
                contact_channel="telegram",
                problem_description="Інший запит",
                status="contacted",
            )
            s.add_all([lead, other_lead])
            await s.commit()
            lead_id = lead.id
            other_lead_id = other_lead.id

        app = create_app()

        async def _override_db():
            async with session_maker() as s:
                yield s

        app.dependency_overrides[get_db] = _override_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # AC-4: export requires an admin session
            r_unauth_export = await client.get(
                "/admin/leads/export.csv",
                follow_redirects=False,
            )
            assert r_unauth_export.status_code == 303
            assert r_unauth_export.headers["location"] == "/admin/login"

            r_login = await client.post(
                "/admin/login",
                data={
                    "email": settings.admin_email,
                    "password": settings.admin_password.get_secret_value(),
                },
                follow_redirects=False,
            )
            assert r_login.status_code == 303
            r_dash = await client.get("/admin/")
            assert r_dash.status_code == 200
            csrf = _extract_csrf(r_dash.text)

            # AC-3: search finds the lead by name/description and hides unrelated leads
            r_search = await client.get("/admin/leads", params={"q": search_token})
            assert r_search.status_code == 200
            assert f"Іван {search_token}" in r_search.text
            assert f"other_{unique}" not in r_search.text

            # AC-3: status filter combines with search
            r_filtered = await client.get(
                "/admin/leads",
                params={"q": search_token, "status": "won"},
            )
            assert r_filtered.status_code == 200
            assert "За цим фільтром нічого не знайдено" in r_filtered.text

            # AC-5: lead card shows context and audit details
            r_detail = await client.get(f"/admin/leads/{lead_id}")
            assert r_detail.status_code == 200
            assert f"Іван {search_token}" in r_detail.text
            assert "Експрес-аудит" in r_detail.text
            assert "78 / 100" in r_detail.text
            assert "321" in r_detail.text
            assert "Content-Security-Policy" in r_detail.text
            assert "entry_cta" in r_detail.text
            assert "hero · Перевірити" in r_detail.text

            # AC-5: unknown lead -> 404
            r_missing = await client.get(f"/admin/leads/{uuid.uuid4()}")
            assert r_missing.status_code == 404

            # AC-1: note without CSRF rejected, empty note rejected
            r_note_no_csrf = await client.post(
                f"/admin/leads/{lead_id}/notes",
                data={"body": "Без CSRF"},
            )
            assert r_note_no_csrf.status_code == 403
            r_note_empty = await client.post(
                f"/admin/leads/{lead_id}/notes",
                data={"csrf_token": csrf, "body": "   "},
            )
            assert r_note_empty.status_code == 422
            r_note_long = await client.post(
                f"/admin/leads/{lead_id}/notes",
                data={"csrf_token": csrf, "body": "x" * 2001},
            )
            assert r_note_long.status_code == 422

            note_text = f"Домовились про дзвінок {unique}"
            r_note = await client.post(
                f"/admin/leads/{lead_id}/notes",
                data={"csrf_token": csrf, "body": note_text},
                follow_redirects=False,
            )
            assert r_note.status_code == 303
            assert r_note.headers["location"] == f"/admin/leads/{lead_id}"

            r_detail_after_note = await client.get(f"/admin/leads/{lead_id}")
            assert note_text in r_detail_after_note.text
            assert settings.admin_email in r_detail_after_note.text

            # AC-2: status change records old/new status and author; same status is a no-op
            r_status = await client.post(
                f"/admin/leads/{lead_id}/status",
                data={
                    "csrf_token": csrf,
                    "status": "won",
                    "redirect_to": f"/admin/leads/{lead_id}",
                },
                follow_redirects=False,
            )
            assert r_status.status_code == 303
            assert r_status.headers["location"] == f"/admin/leads/{lead_id}"
            r_same = await client.post(
                f"/admin/leads/{lead_id}/status",
                data={
                    "csrf_token": csrf,
                    "status": "won",
                    "redirect_to": f"/admin/leads/{lead_id}",
                },
                follow_redirects=False,
            )
            assert r_same.status_code == 303

            # Unsafe redirect targets are ignored (no open redirect)
            r_safe_redirect = await client.post(
                f"/admin/leads/{lead_id}/status",
                data={
                    "csrf_token": csrf,
                    "status": "won",
                    "redirect_to": "https://evil.example/",
                },
                follow_redirects=False,
            )
            assert r_safe_redirect.status_code == 303
            assert r_safe_redirect.headers["location"] == "/admin/leads"

            async with session_maker() as s:
                activities = (
                    (
                        await s.execute(
                            select(LeadActivity)
                            .where(LeadActivity.lead_id == lead_id)
                            .order_by(LeadActivity.created_at)
                        )
                    )
                    .scalars()
                    .all()
                )
                kinds = [activity.kind for activity in activities]
                assert kinds == ["note", "status_change"]
                note = activities[0]
                assert note.body == note_text
                assert note.author_email == settings.admin_email
                change = activities[1]
                assert change.old_status == "new"
                assert change.new_status == "won"
                assert change.author_email == settings.admin_email

                stats = await admin_service.get_dashboard_stats(s)
                assert stats.won_leads >= 1
                assert stats.in_progress_leads >= 1
                assert stats.total_leads >= 2
                assert admin_service.LEADS_PAGE_SIZE == 25

            # AC-4: export respects filters, has BOM, header, and formula protection
            r_export = await client.get(
                "/admin/leads/export.csv",
                params={"q": unique},
            )
            assert r_export.status_code == 200
            assert r_export.headers["content-type"].startswith("text/csv")
            assert r_export.headers["content-disposition"].startswith("attachment;")
            assert r_export.headers["cache-control"] == "no-store"
            raw = r_export.content
            assert raw.startswith(b"\xef\xbb\xbf")
            rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
            assert rows[0][0] == "created_at"
            assert len(rows) == 3
            sanitized = [row for row in rows[1:] if row[2].startswith("'=")]
            assert len(sanitized) == 1
            filtered_export = await client.get(
                "/admin/leads/export.csv",
                params={"q": search_token},
            )
            filtered_rows = list(
                csv.reader(io.StringIO(filtered_export.content.decode("utf-8-sig")))
            )
            assert len(filtered_rows) == 2

            # AC-5: pagination helper returns one item per page with correct totals
            async with session_maker() as s:
                page = await admin_service.list_leads_page(
                    s,
                    search=unique,
                    page=1,
                    page_size=1,
                )
                assert len(page.items) == 1
                assert page.total >= 2
                assert page.pages >= 2
    finally:
        async with session_maker() as s:
            for temp_id in (lead_id, other_lead_id):
                if temp_id is None:
                    continue
                temp_lead = await s.get(Lead, temp_id)
                if temp_lead is not None:
                    await s.delete(temp_lead)
            temp_audit = await s.get(AuditRun, audit_id)
            if temp_audit is not None:
                await s.delete(temp_audit)
            await s.commit()
        await page_cache.invalidate_all_pages()
        await page_cache.close()
        await test_engine.dispose()
