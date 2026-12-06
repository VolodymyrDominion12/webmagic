import logging
import time

from webmagic.core.redis import page_cache
from webmagic.core.security import hash_client_ip

logger = logging.getLogger(__name__)


class RateLimiter:
    """Redis-backed fixed-window rate limiter with in-memory fallback."""

    def __init__(self) -> None:
        self._memory_hits: dict[str, list[float]] = {}

    async def allow(
        self,
        scope: str,
        ip_address: str,
        max_requests: int,
        window_seconds: int,
    ) -> bool:
        ip_hash = hash_client_ip(ip_address)
        key = f"rl:{scope}:{ip_hash}"

        client = page_cache._client
        if client is not None:
            try:
                count = await client.incr(key)
                if count == 1:
                    await client.expire(key, window_seconds)
                return int(count) <= max_requests
            except Exception as exc:
                logger.warning("Redis rate limiter fallback for scope=%s: %s", scope, exc)

        now = time.monotonic()
        hits = [t for t in self._memory_hits.get(key, []) if now - t < window_seconds]
        if len(hits) >= max_requests:
            self._memory_hits[key] = hits
            return False
        hits.append(now)
        self._memory_hits[key] = hits
        return True

    async def reset_scope(self, scope: str, ip_address: str) -> None:
        ip_hash = hash_client_ip(ip_address)
        key = f"rl:{scope}:{ip_hash}"
        self._memory_hits.pop(key, None)
        client = page_cache._client
        if client is not None:
            try:
                await client.delete(key)
            except Exception as exc:
                logger.warning("Redis rate limiter reset warning: %s", exc)


rate_limiter = RateLimiter()
