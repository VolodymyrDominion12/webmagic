import logging

from redis.asyncio import Redis

from webmagic.core.config import settings

logger = logging.getLogger(__name__)


class PageCache:
    """Thin async Redis wrapper for SSR HTML and sitemap caching with graceful fallback."""

    def __init__(self, redis_url: str, ttl_seconds: int, enabled: bool = True) -> None:
        self._redis_url = redis_url
        self._ttl_seconds = ttl_seconds
        self._enabled = enabled
        self._client: Redis | None = None

    async def connect(self) -> None:
        if not self._enabled:
            return
        self._client = Redis.from_url(
            self._redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def page_key(locale: str, slug: str) -> str:
        return f"ssr:page:{locale}:{slug or '__home__'}"

    @staticmethod
    def sitemap_key() -> str:
        return "ssr:sitemap:xml"

    async def get(self, key: str) -> str | None:
        if not self._enabled or self._client is None:
            return None
        try:
            raw = await self._client.get(key)
            return raw if isinstance(raw, str) else None
        except Exception as exc:
            logger.warning("Redis GET failed for key=%s: %s", key, exc)
            return None

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        if not self._enabled or self._client is None:
            return
        try:
            await self._client.set(key, value, ex=ttl or self._ttl_seconds)
        except Exception as exc:
            logger.warning("Redis SET failed for key=%s: %s", key, exc)

    async def invalidate_page(self, locale: str, slug: str) -> None:
        if not self._enabled or self._client is None:
            return
        try:
            await self._client.delete(self.page_key(locale, slug), self.sitemap_key())
        except Exception as exc:
            logger.warning("Redis DEL failed for page=%s/%s: %s", locale, slug, exc)

    async def invalidate_all_pages(self) -> None:
        if not self._enabled or self._client is None:
            return
        try:
            keys = [k async for k in self._client.scan_iter(match="ssr:*")]
            if keys:
                await self._client.delete(*keys)
        except Exception as exc:
            logger.warning("Redis scan/delete failed: %s", exc)

    async def ping(self) -> bool:
        if not self._enabled or self._client is None:
            return False
        try:
            return bool(await self._client.ping())
        except Exception:
            return False


page_cache = PageCache(
    redis_url=settings.redis_url,
    ttl_seconds=settings.ssr_cache_ttl_seconds,
    enabled=settings.ssr_cache_enabled,
)
