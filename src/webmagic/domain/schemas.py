import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SLUG_PATTERN = re.compile(r"^[a-z0-9-]*$")


class PageCreateSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    slug: str = Field(max_length=160)
    locale: Literal["uk", "en"] = "uk"
    page_type: Literal["home", "landing", "service_hub", "legal"] = "landing"
    category: str | None = Field(default=None, max_length=64)
    status: Literal["draft", "published", "archived"] = "draft"
    internal_title: str = Field(min_length=1, max_length=200)
    h1: str = Field(min_length=1, max_length=200)
    seo_title: str = Field(min_length=1, max_length=120)
    seo_description: str = Field(min_length=1, max_length=320)
    seo_robots: str = Field(default="index,follow", max_length=64)
    canonical_url: str | None = Field(default=None, max_length=300)
    og_image_url: str | None = Field(default=None, max_length=300)
    schema_service_json: dict[str, Any] | None = None
    sitemap_priority: Decimal = Field(default=Decimal("0.8"), ge=Decimal("0.1"), le=Decimal("1.0"))

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        if not SLUG_PATTERN.fullmatch(value):
            raise ValueError("Slug must contain only lowercase ASCII letters, digits, and hyphens.")
        return value


class BlockPublicResponse(BaseModel):
    id: uuid.UUID
    block_type: str
    anchor_id: str | None
    sort_order: int
    content: dict[str, Any]


class PagePublicResponse(BaseModel):
    id: uuid.UUID
    slug: str
    locale: str
    page_type: str
    category: str | None
    h1: str
    seo_title: str
    seo_description: str
    canonical_url: str
    updated_at: datetime
    blocks: list[BlockPublicResponse]


class LeadCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_name: str = Field(min_length=1, max_length=120)
    contact: str = Field(min_length=2, max_length=160)
    contact_channel: Literal["telegram", "viber", "phone", "email"] = "telegram"
    site_url: str | None = Field(default=None, max_length=300)
    problem_description: str | None = Field(default=None, max_length=2000)
    selected_package: str | None = Field(default=None, max_length=120)
    source_slug: str | None = Field(default=None, max_length=160)
    audit_run_id: uuid.UUID | None = None
    utm_json: dict[str, str] = Field(default_factory=dict)
    website_hp: str | None = Field(default=None, max_length=200)


class LeadCreateResponse(BaseModel):
    status: str = "ok"
    lead_id: uuid.UUID | None = None
    message: str


class AuditQuickRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: str = Field(min_length=3, max_length=500)


class AuditCheckBadge(BaseModel):
    key: str
    label: str
    ok: bool
    detail: str


class AuditQuickResponse(BaseModel):
    audit_run_id: uuid.UUID
    target_url: str
    final_url: str
    http_status: int
    ttfb_ms: int
    health_score: int
    ssl_ok: bool
    ssl_days_left: int | None
    redirects_count: int
    badges: list[AuditCheckBadge]
    positives: list[str]
    recommendations: list[str]
    friendly_summary: str
