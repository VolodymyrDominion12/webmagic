from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "WebMagic"
    site_base_url: str = "https://webmagic.tech"
    default_locale: str = "uk"
    secret_key: SecretStr = Field(default_factory=lambda: SecretStr(""))

    database_url: str = "postgresql+asyncpg://webmagic:webmagic_dev_password@postgres:5432/webmagic"
    redis_url: str = "redis://redis:6379/0"
    ssr_cache_ttl_seconds: int = 3600
    ssr_cache_enabled: bool = True

    contact_telegram_url: str = "https://t.me/webmagic_tech"
    contact_email: str = "hello@webmagic.tech"

    # Optional web analytics. Empty provider = no third-party script is loaded at all.
    # ga4: analytics_id is the Measurement ID (G-XXXXXXX); plausible: the site domain.
    analytics_provider: Literal["", "ga4", "plausible"] = ""
    analytics_id: str = Field(default="", pattern=r"^[A-Za-z0-9.\-]*$", max_length=80)

    admin_email: str = "admin@webmagic.tech"
    admin_password: SecretStr = Field(default_factory=lambda: SecretStr("change-me-before-prod"))
    admin_session_ttl_seconds: int = 86400

    telegram_bot_token: SecretStr = Field(default_factory=lambda: SecretStr(""))
    telegram_chat_id: str = ""

    lead_rate_limit_max: int = 5
    lead_rate_limit_window_seconds: int = 600
    audit_rate_limit_max: int = 5
    audit_rate_limit_window_seconds: int = 900

    ai_provider: str = "gemini"
    ai_api_key: SecretStr = Field(default_factory=lambda: SecretStr(""))
    ai_model: str = "gemini-2.5-flash"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: float = 35.0

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def canonical_base_url(self) -> str:
        return self.site_base_url.rstrip("/")


settings = Settings()
