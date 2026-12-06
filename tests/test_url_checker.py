import uuid
from unittest.mock import AsyncMock

import httpx
import pytest

from webmagic.domain.models import AuditRun, Lead
from webmagic.services.telegram import format_lead_telegram_message
from webmagic.services.url_checker import (
    UnsafeUrlError,
    normalize_and_validate_url,
    resolve_and_assert_public_host,
    run_quick_audit,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "javascript:alert(1)",
        "http://localhost/admin",
        "http://service.internal/metrics",
        "https://user:pass@example.com",
        "https://example.com:8080/test",
        "",
    ],
)
def test_normalize_rejects_unsafe_urls_spec_005_ac1(bad_url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        normalize_and_validate_url(bad_url)


@pytest.mark.parametrize(
    "private_ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.5.10",
        "192.168.1.1",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "fc00::1",
    ],
)
@pytest.mark.asyncio
async def test_ssrf_blocks_private_ip_literals_spec_005_ac1(private_ip: str) -> None:
    with pytest.raises(UnsafeUrlError):
        await resolve_and_assert_public_host(private_ip)


@pytest.mark.asyncio
async def test_ssrf_blocks_domain_resolving_to_private_ip_spec_005_ac1() -> None:
    async def fake_dns(_hostname: str) -> list[str]:
        return ["93.184.216.34", "10.0.0.8"]

    with pytest.raises(UnsafeUrlError):
        await resolve_and_assert_public_host("evil-rebind.example", resolver=fake_dns)


@pytest.mark.asyncio
async def test_ssrf_blocks_redirect_to_cloud_metadata_spec_005_ac2() -> None:
    async def fake_dns(hostname: str) -> list[str]:
        if hostname == "public.example":
            return ["93.184.216.34"]
        return ["169.254.169.254"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "public.example":
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data/"},
            )
        raise AssertionError("Should never connect to metadata endpoint!")

    transport = httpx.MockTransport(handler)
    mock_db = AsyncMock()

    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        with pytest.raises(UnsafeUrlError):
            await run_quick_audit(
                db=mock_db,
                raw_url="https://public.example",
                client_ip="198.51.100.10",
                http_client=client,
                dns_resolver=fake_dns,
            )


def test_telegram_message_escapes_html_and_includes_context() -> None:
    lead = Lead(
        id=uuid.uuid4(),
        source_slug="likuvannya-sajtiv-vid-virusiv",
        client_name="<b>Олег</b>",
        contact="@oleg_biz",
        contact_channel="telegram",
        site_url="https://shop.example.ua",
        selected_package="Комплексний захист",
        problem_description="Редирект <script>alert(1)</script>",
        utm_json={"utm_source": "google", "utm_campaign": "virus_ua"},
    )
    audit = AuditRun(
        id=uuid.uuid4(),
        target_url="https://shop.example.ua",
        http_status=200,
        ttfb_ms=310,
        health_score=85,
        checks_json={},
        client_ip_hash="hash",
    )

    msg = format_lead_telegram_message(lead, audit)
    assert "&lt;b&gt;Олег&lt;/b&gt;" in msg
    assert "<script>" not in msg
    assert "Комплексний захист" in msg
    assert "85/100" in msg
    assert "utm_source=google" in msg
