import os
import uuid
from unittest.mock import AsyncMock

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from webmagic.core.database import get_db
from webmagic.core.ratelimit import rate_limiter
from webmagic.core.redis import page_cache
from webmagic.domain.models import AuditRun, Lead, Page
from webmagic.main import create_app
from webmagic.services import leads as leads_service
from webmagic.services.seed import seed_database
from webmagic.services.url_checker import run_quick_audit

INTEGRATION_DB_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not INTEGRATION_DB_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL + Redis Phase 3 integration tests.",
)


@pytest.mark.asyncio
async def test_quick_audit_persistence_and_lead_pipeline_with_honeypot_and_ratelimit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert INTEGRATION_DB_URL is not None
    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with session_maker() as seed_session:
        await seed_database(seed_session)

    await page_cache.connect()
    test_ip = f"203.0.113.{uuid.uuid4().int % 200 + 1}"
    await rate_limiter.reset_scope("leads", test_ip)
    await rate_limiter.reset_scope("audit", test_ip)

    created_audit_ids: list[uuid.UUID] = []
    created_lead_ids: list[uuid.UUID] = []

    try:
        # 1. SPEC-005 AC-3: Express URL audit saves AuditRun with hashed IP and scores cleanly
        async def fake_dns(_hostname: str) -> list[str]:
            return ["93.184.216.34"]

        async def fake_ssl(_hostname: str) -> int:
            return 60

        def site_handler(_request: httpx.Request) -> httpx.Response:
            html = (
                "<!doctype html><html><head>"
                "<title>Мій Магазин</title>"
                '<meta name="description" content="Найкращі товари для дому.">'
                '<link rel="canonical" href="https://client-shop.example/">'
                "</head><body><h1>Магазин</h1></body></html>"
            )
            return httpx.Response(
                200,
                headers={
                    "Strict-Transport-Security": "max-age=31536000",
                    "X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "SAMEORIGIN",
                    "Referrer-Policy": "strict-origin-when-cross-origin",
                    "Content-Security-Policy": "default-src 'self'",
                },
                text=html,
            )

        async with (
            session_maker() as db,
            httpx.AsyncClient(
                transport=httpx.MockTransport(site_handler), follow_redirects=False
            ) as mock_http,
        ):
            audit_res = await run_quick_audit(
                db=db,
                raw_url="client-shop.example",
                client_ip=test_ip,
                http_client=mock_http,
                dns_resolver=fake_dns,
                ssl_fetcher=fake_ssl,
            )
            created_audit_ids.append(audit_res.audit_run_id)
            assert audit_res.health_score == 100
            assert audit_res.ssl_ok is True
            assert audit_res.ssl_days_left == 60

            stored_run = await db.get(AuditRun, audit_res.audit_run_id)
            assert stored_run is not None
            assert stored_run.client_ip_hash != test_ip
            assert len(stored_run.client_ip_hash) == 64

        # 2. Mock Telegram notifier for API tests
        mock_notify = AsyncMock(return_value=True)
        monkeypatch.setattr(leads_service.telegram_notifier, "notify_new_lead", mock_notify)

        app = create_app()

        async def _override_db():
            async with session_maker() as s:
                yield s

        app.dependency_overrides[get_db] = _override_db

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # SPEC-004 AC-3 / SPEC-005 AC-4: Valid JSON lead links page+audit & alerts Telegram
            r_lead = await client.post(
                "/api/v1/leads",
                headers={"X-Forwarded-For": test_ip},
                json={
                    "client_name": "Марія",
                    "contact": "@mariia_shop",
                    "contact_channel": "telegram",
                    "site_url": "https://client-shop.example/",
                    "problem_description": "Потрібно прискорити магазин",
                    "selected_package": "Комплексний захист",
                    "source_slug": "likuvannya-sajtiv-vid-virusiv",
                    "audit_run_id": str(audit_res.audit_run_id),
                    "utm_json": {"utm_source": "google", "utm_campaign": "rescue"},
                },
            )
            assert r_lead.status_code == 200
            lead_payload = r_lead.json()
            assert lead_payload["status"] == "ok"
            lead_id = uuid.UUID(lead_payload["lead_id"])
            created_lead_ids.append(lead_id)
            assert mock_notify.await_count == 1

            async with session_maker() as check_db:
                lead_row = await check_db.get(Lead, lead_id)
                virus_page = (
                    await check_db.execute(
                        select(Page).where(Page.slug == "likuvannya-sajtiv-vid-virusiv")
                    )
                ).scalar_one()
                assert lead_row is not None
                assert lead_row.source_page_id == virus_page.id
                assert lead_row.audit_run_id == audit_res.audit_run_id
                assert lead_row.telegram_notified_at is not None

            # HTMX lead form returns HTML success fragment
            r_htmx = await client.post(
                "/api/v1/leads",
                headers={"HX-Request": "true", "X-Forwarded-For": test_ip},
                data={
                    "client_name": "Андрій",
                    "contact": "+380991112233",
                    "source_slug": "likuvannya-sajtiv-vid-virusiv",
                    "utm_source": "telegram",
                    "entry_cta": "help-now · Терміново отримати допомогу",
                },
            )
            assert r_htmx.status_code == 200
            assert "Андрій, вашу заявку прийнято!" in r_htmx.text
            assert mock_notify.await_count == 2

            async with session_maker() as check_db:
                andrii = (
                    await check_db.execute(select(Lead).where(Lead.contact == "+380991112233"))
                ).scalar_one()
                created_lead_ids.append(andrii.id)
                assert andrii.utm_json["entry_cta"] == "help-now · Терміново отримати допомогу"
                assert andrii.utm_json["utm_source"] == "telegram"

            # SPEC-004 AC-4: Honeypot filled -> silent 200 OK, no DB insert, no Telegram call
            r_spam = await client.post(
                "/api/v1/leads",
                headers={"X-Forwarded-For": test_ip},
                json={
                    "client_name": "SpamBot",
                    "contact": "spam@evil.bot",
                    "website_hp": "https://spam-link.example",
                },
            )
            assert r_spam.status_code == 200
            assert r_spam.json()["lead_id"] is None
            assert mock_notify.await_count == 2  # Unchanged!

            async with session_maker() as check_db:
                spam_row = (
                    await check_db.execute(select(Lead).where(Lead.contact == "spam@evil.bot"))
                ).scalar_one_or_none()
                assert spam_row is None

            # SPEC-005 AC-5: Rate limit triggers 429 after 5 lead requests (we already sent 3)
            for idx in range(2):
                r_ok = await client.post(
                    "/api/v1/leads",
                    headers={"X-Forwarded-For": test_ip},
                    json={
                        "client_name": f"SpamTest{idx}",
                        "contact": f"bot{idx}@example.com",
                        "website_hp": "trigger-hp-no-db",
                    },
                )
                assert r_ok.status_code == 200

            r_limited = await client.post(
                "/api/v1/leads",
                headers={"X-Forwarded-For": test_ip},
                json={"client_name": "TooMany", "contact": "@toomany"},
            )
            assert r_limited.status_code == 429

            # API endpoint blocks SSRF with 422
            r_ssrf = await client.post(
                "/api/v1/audit/quick",
                headers={"X-Forwarded-For": test_ip},
                json={"url": "http://127.0.0.1/admin"},
            )
            assert r_ssrf.status_code == 422
    finally:
        await rate_limiter.reset_scope("leads", test_ip)
        await rate_limiter.reset_scope("audit", test_ip)
        await page_cache.close()
        async with session_maker() as cleanup:
            for lid in created_lead_ids:
                row = await cleanup.get(Lead, lid)
                if row is not None:
                    await cleanup.delete(row)
            for aid in created_audit_ids:
                run = await cleanup.get(AuditRun, aid)
                if run is not None:
                    await cleanup.delete(run)
            await cleanup.commit()
        await test_engine.dispose()
