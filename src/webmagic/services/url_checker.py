import asyncio
import ipaddress
import socket
import ssl
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.security import hash_client_ip
from webmagic.domain.models import AuditRun
from webmagic.domain.schemas import AuditCheckBadge, AuditQuickResponse

MAX_REDIRECTS = 3
MAX_BODY_BYTES = 1_048_576  # 1 MB
ALLOWED_PORTS = {None, 80, 443}
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}
SECURITY_HEADERS = (
    ("strict-transport-security", "HSTS"),
    ("content-security-policy", "CSP"),
    ("x-content-type-options", "X-Content-Type-Options"),
    ("x-frame-options", "X-Frame-Options"),
    ("referrer-policy", "Referrer-Policy"),
)

DnsResolver = Callable[[str], Awaitable[list[str]]]
SslDaysFetcher = Callable[[str], Awaitable[int | None]]


class UnsafeUrlError(ValueError):
    """Raised when a URL fails validation or resolves to a restricted/private IP (SSRF)."""


class AuditFetchError(RuntimeError):
    """Raised when the target site cannot be reached within safe timeouts."""


def normalize_and_validate_url(raw_url: str) -> str:
    candidate = raw_url.strip()
    if not candidate:
        raise UnsafeUrlError("Вкажіть адресу сайту.")

    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlsplit(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise UnsafeUrlError("Дозволені лише адреси з протоколом http:// або https://.")

    if parsed.username or parsed.password:
        raise UnsafeUrlError("Облікові дані в URL заборонені.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UnsafeUrlError("Некоректне доменне ім'я сайту.")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal", ".localhost")):
        raise UnsafeUrlError("Внутрішні та локальні адреси заборонені для перевірки.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeUrlError("Некоректний порт в адресі сайту.") from exc

    if port not in ALLOWED_PORTS:
        raise UnsafeUrlError("Підтримуються лише стандартні веб-порти 80 та 443.")

    return parsed.geturl()


def _is_ip_public(ip_text: str) -> bool:
    ip = ipaddress.ip_address(ip_text)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def default_dns_resolver(hostname: str) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        ip_str = str(sockaddr[0])
        if ip_str not in ips:
            ips.append(ip_str)
    return ips


async def resolve_and_assert_public_host(
    hostname: str,
    resolver: DnsResolver = default_dns_resolver,
) -> list[str]:
    # Direct IP literal check before DNS
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if not _is_ip_public(hostname):
            raise UnsafeUrlError("Приватні та локальні IP-адреси заблоковані політикою безпеки.")
        return [hostname]

    try:
        resolved_ips = await resolver(hostname)
    except OSError as exc:
        raise AuditFetchError(f"Не вдалося знайти домен '{hostname}' у DNS.") from exc

    if not resolved_ips:
        raise AuditFetchError(f"Домен '{hostname}' не має DNS-записів.")

    for ip_str in resolved_ips:
        if not _is_ip_public(ip_str):
            raise UnsafeUrlError("Адреса веде на приватну або внутрішню мережу.")

    return resolved_ips


async def default_ssl_days_fetcher(hostname: str) -> int | None:
    ctx = ssl.create_default_context()
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(hostname, 443, ssl=ctx, server_hostname=hostname),
            timeout=3.0,
        )
        try:
            ssl_obj = writer.get_extra_info("ssl_object")
            if ssl_obj is None:
                return None
            cert = ssl_obj.getpeercert()
            not_after = cert.get("notAfter") if isinstance(cert, dict) else None
            if not isinstance(not_after, str):
                return None
            expiry = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
            delta = expiry - datetime.now(UTC)
            return max(0, delta.days)
        finally:
            writer.close()
            await writer.wait_closed()
            _ = reader
    except Exception:
        return None


def _analyze_response(
    final_url: str,
    http_status: int,
    ttfb_ms: int,
    headers: httpx.Headers,
    html_text: str,
    ssl_days_left: int | None,
    redirects_count: int,
) -> tuple[int, list[AuditCheckBadge], list[str], list[str], str, dict[str, Any]]:
    score = 0
    badges: list[AuditCheckBadge] = []
    positives: list[str] = []
    recommendations: list[str] = []

    # 1. HTTPS & SSL (25 points)
    is_https = urlsplit(final_url).scheme == "https"
    ssl_good = is_https and (ssl_days_left is None or ssl_days_left > 14)
    if is_https:
        score += 15
        if ssl_days_left is not None and ssl_days_left > 14:
            score += 10
            positives.append(f"HTTPS активний, SSL-сертифікат дійсний ще {ssl_days_left} дн.")
            badges.append(
                AuditCheckBadge(
                    key="ssl",
                    label="HTTPS / SSL",
                    ok=True,
                    detail=f"Дійсний ({ssl_days_left} дн.)",
                )
            )
        elif ssl_days_left is not None:
            recommendations.append(
                f"SSL-сертифікат закінчується через {ssl_days_left} дн. — варто налаштувати "
                "автооновлення Let's Encrypt."
            )
            badges.append(
                AuditCheckBadge(
                    key="ssl",
                    label="HTTPS / SSL",
                    ok=False,
                    detail=f"Залишилось {ssl_days_left} дн.",
                )
            )
        else:
            score += 10
            positives.append("Сайт працює по захищеному протоколу HTTPS.")
            badges.append(
                AuditCheckBadge(key="ssl", label="HTTPS / SSL", ok=True, detail="HTTPS активний")
            )
    else:
        recommendations.append(
            "Перевести сайт на HTTPS із 301-редиректом — базовий фактор довіри браузерів і Google."
        )
        badges.append(
            AuditCheckBadge(key="ssl", label="HTTPS / SSL", ok=False, detail="Немає HTTPS")
        )

    # 2. Speed TTFB (25 points)
    if ttfb_ms < 500:
        score += 25
        positives.append(f"Сервер відповідає швидко ({ttfb_ms} мс).")
        badges.append(
            AuditCheckBadge(key="speed", label="Швидкість (TTFB)", ok=True, detail=f"{ttfb_ms} мс")
        )
    elif ttfb_ms <= 1200:
        score += 15
        recommendations.append(
            f"Відповідь сервера {ttfb_ms} мс — кешування сторінок легко прискорить її у 2–3 рази."
        )
        badges.append(
            AuditCheckBadge(key="speed", label="Швидкість (TTFB)", ok=True, detail=f"{ttfb_ms} мс")
        )
    else:
        score += 5
        recommendations.append(
            f"Повільний старт сторінки ({ttfb_ms} мс). Зазвичай вирішується кешем і оптимізацією "
            "БД без зміни дизайну."
        )
        badges.append(
            AuditCheckBadge(key="speed", label="Швидкість (TTFB)", ok=False, detail=f"{ttfb_ms} мс")
        )

    # 3. Security Headers (25 points)
    present_headers: list[str] = []
    missing_headers: list[str] = []
    for hdr_key, hdr_label in SECURITY_HEADERS:
        if headers.get(hdr_key):
            score += 5
            present_headers.append(hdr_label)
        else:
            missing_headers.append(hdr_label)

    if len(present_headers) >= 3:
        positives.append(f"Налаштовані базові захисні заголовки ({len(present_headers)}/5).")
        badges.append(
            AuditCheckBadge(
                key="headers",
                label="Захисні заголовки",
                ok=True,
                detail=f"{len(present_headers)} з 5",
            )
        )
    else:
        recommendations.append(
            f"Додати HTTP-заголовки безпеки ({', '.join(missing_headers[:3])}) — "
            "це 15 хвилин налаштування веб-сервера для захисту від XSS і клікджекінгу."
        )
        badges.append(
            AuditCheckBadge(
                key="headers",
                label="Захисні заголовки",
                ok=False,
                detail=f"{len(present_headers)} з 5",
            )
        )

    # 4. Basic SEO tags (25 points)
    soup = BeautifulSoup(html_text, "html.parser")
    title_tag = soup.find("title")
    title_text = title_tag.get_text(strip=True) if title_tag else ""
    desc_tag = soup.find("meta", attrs={"name": "description"})
    desc_text = str(desc_tag.get("content", "")).strip() if desc_tag else ""
    h1_count = len(soup.find_all("h1"))
    canonical_tag = soup.find("link", attrs={"rel": "canonical"})
    has_canonical = bool(canonical_tag and canonical_tag.get("href"))

    seo_points = 0
    seo_missing: list[str] = []
    if title_text:
        seo_points += 8
    else:
        seo_missing.append("<title>")
    if desc_text:
        seo_points += 7
    else:
        seo_missing.append("meta description")
    if h1_count == 1:
        seo_points += 5
    else:
        seo_missing.append(f"єдиний <h1> (зараз {h1_count})")
    if has_canonical:
        seo_points += 5
    else:
        seo_missing.append("canonical")

    score += seo_points
    if seo_points >= 20:
        positives.append("Базова SEO-розмітка сторінки в хорошому стані.")
        badges.append(AuditCheckBadge(key="seo", label="Базове SEO", ok=True, detail="Ок"))
    else:
        recommendations.append(
            f"Підправити базові SEO-теги ({', '.join(seo_missing)}) — швидкий плюс у Google."
        )
        badges.append(
            AuditCheckBadge(
                key="seo",
                label="Базове SEO",
                ok=False,
                detail=f"Потрібно додати: {', '.join(seo_missing[:2])}",
            )
        )

    if score >= 80:
        summary = (
            "Чудова база! Сайт уже добре тримається — залишилися легкі точкові штрихи, "
            "які можна зробити швидко та без втручання в дизайн."
        )
    elif score >= 55:
        summary = (
            "Сайт працює стабільно, і серйозної перебудови НЕ потрібно. "
            "2–3 точкові технічні правки помітно прискорять його та підсилять позиції в Google."
        )
    else:
        summary = (
            "Є кілька важливих вузьких місць, але не хвилюйтеся — більшість із них вирішуються "
            "точково за 1–2 дні без створення сайту з нуля."
        )

    checks_payload = {
        "final_url": final_url,
        "redirects_count": redirects_count,
        "ssl_ok": ssl_good,
        "ssl_days_left": ssl_days_left,
        "present_security_headers": present_headers,
        "missing_security_headers": missing_headers,
        "seo": {
            "has_title": bool(title_text),
            "has_description": bool(desc_text),
            "h1_count": h1_count,
            "has_canonical": has_canonical,
        },
        "positives": positives,
        "recommendations": recommendations,
        "friendly_summary": summary,
    }
    return score, badges, positives, recommendations, summary, checks_payload


async def run_quick_audit(
    db: AsyncSession,
    raw_url: str,
    client_ip: str,
    http_client: httpx.AsyncClient | None = None,
    dns_resolver: DnsResolver = default_dns_resolver,
    ssl_fetcher: SslDaysFetcher = default_ssl_days_fetcher,
) -> AuditQuickResponse:
    current_url = normalize_and_validate_url(raw_url)
    initial_url = current_url

    own_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=httpx.Timeout(connect=3.0, read=5.0, write=3.0, pool=3.0),
        follow_redirects=False,
        headers={
            "User-Agent": "WebMagic-QuickCheck/1.0 (+https://webmagic.tech)",
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
    )

    redirects_count = 0
    final_status = 0
    final_headers = httpx.Headers()
    html_bytes = bytearray()
    ttfb_ms = 0

    try:
        for _ in range(MAX_REDIRECTS + 1):
            parsed = urlsplit(current_url)
            hostname = (parsed.hostname or "").strip().lower()
            await resolve_and_assert_public_host(hostname, resolver=dns_resolver)

            started = time.perf_counter()
            try:
                async with client.stream("GET", current_url) as resp:
                    ttfb_ms = max(1, int((time.perf_counter() - started) * 1000))
                    final_status = resp.status_code
                    final_headers = resp.headers

                    if 300 <= resp.status_code < 400 and resp.headers.get("location"):
                        if redirects_count >= MAX_REDIRECTS:
                            raise AuditFetchError("Забагато редиректів на сайті (понад 3).")
                        next_raw = urljoin(current_url, resp.headers["location"])
                        current_url = normalize_and_validate_url(next_raw)
                        redirects_count += 1
                        continue

                    html_bytes = bytearray()
                    async for chunk in resp.aiter_bytes():
                        remaining = MAX_BODY_BYTES - len(html_bytes)
                        if remaining <= 0:
                            break
                        html_bytes.extend(chunk[:remaining])
                    break
            except httpx.HTTPError as exc:
                raise AuditFetchError(
                    "Не вдалося дочекатися відповіді від сайту за 5 секунд. "
                    "Перевірте адресу або доступність хостингу."
                ) from exc
    finally:
        if own_client:
            await client.aclose()

    final_parsed = urlsplit(current_url)
    ssl_days_left: int | None = None
    if final_parsed.scheme == "https" and final_parsed.hostname:
        ssl_days_left = await ssl_fetcher(final_parsed.hostname)

    html_text = html_bytes.decode("utf-8", errors="replace")
    score, badges, positives, recommendations, summary, checks_json = _analyze_response(
        final_url=current_url,
        http_status=final_status,
        ttfb_ms=ttfb_ms,
        headers=final_headers,
        html_text=html_text,
        ssl_days_left=ssl_days_left,
        redirects_count=redirects_count,
    )

    run = AuditRun(
        target_url=initial_url,
        http_status=final_status,
        ttfb_ms=ttfb_ms,
        health_score=score,
        checks_json=checks_json,
        client_ip_hash=hash_client_ip(client_ip),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    return AuditQuickResponse(
        audit_run_id=run.id,
        target_url=initial_url,
        final_url=current_url,
        http_status=final_status,
        ttfb_ms=ttfb_ms,
        health_score=score,
        ssl_ok=bool(checks_json["ssl_ok"]),
        ssl_days_left=ssl_days_left,
        redirects_count=redirects_count,
        badges=badges,
        positives=positives,
        recommendations=recommendations,
        friendly_summary=summary,
    )
