import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from webmagic.core.config import settings
from webmagic.core.redis import page_cache

logger = logging.getLogger(__name__)
SESSION_COOKIE_NAME = "wm_admin_session"
_password_hasher = PasswordHasher()


@dataclass(frozen=True)
class AdminSessionData:
    user_id: str
    email: str
    csrf_token: str


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def verify_csrf_token(expected: str, provided: str | None) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(expected, provided)


def hash_client_ip(ip_address: str) -> str:
    secret = settings.secret_key.get_secret_value()
    raw = f"{secret}:{ip_address}".encode()
    return hashlib.sha256(raw).hexdigest()


class AdminSessionStore:
    """Stores admin sessions in Redis with in-memory fallback for isolated tests."""

    def __init__(self, ttl_seconds: int = 86400) -> None:
        self._ttl_seconds = ttl_seconds
        self._memory_sessions: dict[str, tuple[float, AdminSessionData]] = {}
        self._memory_rate_limits: dict[str, list[float]] = {}

    @staticmethod
    def _session_key(token: str) -> str:
        return f"admin:session:{token}"

    @staticmethod
    def _ratelimit_key(ip_hash: str) -> str:
        return f"admin:login_rl:{ip_hash}"

    async def create(self, user_id: str, email: str) -> tuple[str, AdminSessionData]:
        token = secrets.token_urlsafe(32)
        session_data = AdminSessionData(
            user_id=user_id,
            email=email,
            csrf_token=secrets.token_urlsafe(32),
        )
        payload = json.dumps(
            {
                "user_id": session_data.user_id,
                "email": session_data.email,
                "csrf_token": session_data.csrf_token,
            }
        )
        client = page_cache._client
        if client is not None:
            try:
                await client.set(self._session_key(token), payload, ex=self._ttl_seconds)
                return token, session_data
            except Exception as exc:
                logger.warning("Redis session create fallback: %s", exc)
        self._memory_sessions[token] = (time.monotonic() + self._ttl_seconds, session_data)
        return token, session_data

    async def get(self, token: str | None) -> AdminSessionData | None:
        if not token:
            return None
        client = page_cache._client
        if client is not None:
            try:
                raw = await client.get(self._session_key(token))
                if isinstance(raw, str):
                    parsed = json.loads(raw)
                    return AdminSessionData(
                        user_id=str(parsed["user_id"]),
                        email=str(parsed["email"]),
                        csrf_token=str(parsed["csrf_token"]),
                    )
            except Exception as exc:
                logger.warning("Redis session get fallback: %s", exc)
        entry = self._memory_sessions.get(token)
        if entry is None:
            return None
        expires_at, data = entry
        if time.monotonic() > expires_at:
            self._memory_sessions.pop(token, None)
            return None
        return data

    async def delete(self, token: str | None) -> None:
        if not token:
            return
        self._memory_sessions.pop(token, None)
        client = page_cache._client
        if client is not None:
            try:
                await client.delete(self._session_key(token))
            except Exception as exc:
                logger.warning("Redis session delete warning: %s", exc)

    async def is_login_rate_limited(
        self,
        ip_address: str,
        max_attempts: int = 10,
        window_seconds: int = 900,
    ) -> bool:
        ip_hash = hash_client_ip(ip_address)
        client = page_cache._client
        if client is not None:
            try:
                raw = await client.get(self._ratelimit_key(ip_hash))
                if isinstance(raw, str) and int(raw) >= max_attempts:
                    return True
                return False
            except Exception as exc:
                logger.warning("Redis rate-limit read fallback: %s", exc)
        now = time.monotonic()
        attempts = [
            t for t in self._memory_rate_limits.get(ip_hash, []) if now - t < window_seconds
        ]
        self._memory_rate_limits[ip_hash] = attempts
        return len(attempts) >= max_attempts

    async def record_failed_login(self, ip_address: str, window_seconds: int = 900) -> None:
        ip_hash = hash_client_ip(ip_address)
        client = page_cache._client
        if client is not None:
            try:
                key = self._ratelimit_key(ip_hash)
                count = await client.incr(key)
                if count == 1:
                    await client.expire(key, window_seconds)
                return
            except Exception as exc:
                logger.warning("Redis rate-limit incr fallback: %s", exc)
        self._memory_rate_limits.setdefault(ip_hash, []).append(time.monotonic())

    async def clear_failed_logins(self, ip_address: str) -> None:
        ip_hash = hash_client_ip(ip_address)
        self._memory_rate_limits.pop(ip_hash, None)
        client = page_cache._client
        if client is not None:
            try:
                await client.delete(self._ratelimit_key(ip_hash))
            except Exception as exc:
                logger.warning("Redis rate-limit clear warning: %s", exc)


admin_session_store = AdminSessionStore(ttl_seconds=settings.admin_session_ttl_seconds)
