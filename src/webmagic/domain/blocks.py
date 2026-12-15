from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictBlockModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class HeroProofItem(StrictBlockModel):
    label: str = Field(min_length=1, max_length=60)
    before: str = Field(min_length=1, max_length=60)
    after: str = Field(min_length=1, max_length=60)
    status: Literal["ok", "warn"] = "ok"


class HeroStatItem(StrictBlockModel):
    value: str = Field(min_length=1, max_length=32)
    label: str = Field(min_length=2, max_length=80)


class HeroBlock(StrictBlockModel):
    badge: str = Field(min_length=1, max_length=120)
    headline: str = Field(min_length=3, max_length=220)
    subheadline: str = Field(min_length=5, max_length=500)
    primary_cta_text: str = Field(min_length=1, max_length=80)
    primary_cta_href: str = Field(min_length=1, max_length=300)
    secondary_cta_text: str | None = Field(default=None, max_length=80)
    secondary_cta_href: str | None = Field(default=None, max_length=300)
    trust_bullets: list[str] = Field(default_factory=list, max_length=6)
    theme: Literal["dark", "light"] = "dark"
    price_hint: str | None = Field(default=None, max_length=120)
    proof_badge: str | None = Field(default=None, max_length=80)
    proof_title: str | None = Field(default=None, max_length=140)
    proof_items: list[HeroProofItem] = Field(default_factory=list, max_length=4)
    stats: list[HeroStatItem] = Field(default_factory=list, max_length=4)
    platforms: list[str] = Field(default_factory=list, max_length=10)


class PainPointItem(StrictBlockModel):
    icon: str = Field(default="alert-circle", min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=400)


class PainPointsBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=360)
    items: list[PainPointItem] = Field(min_length=2, max_length=6)
    cta_text: str | None = Field(default=None, max_length=60)
    cta_href: str | None = Field(default=None, max_length=200)


class SolutionPillar(StrictBlockModel):
    icon: str = Field(default="sparkles", min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=400)


class AiSolutionBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    lead_text: str = Field(min_length=5, max_length=500)
    pillars: list[SolutionPillar] = Field(min_length=1, max_length=6)
    reassurance_note: str = Field(default="", max_length=300)


class UrlCheckerBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=400)
    placeholder: str = Field(default="https://vash-site.com.ua", max_length=160)
    button_text: str = Field(min_length=1, max_length=80)
    privacy_note: str = Field(default="", max_length=260)


class ProcessStepItem(StrictBlockModel):
    step_number: int = Field(ge=1, le=10)
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=400)
    duration: str | None = Field(default=None, max_length=40)
    deliverable: str | None = Field(default=None, max_length=160)


class ProcessStepsBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    steps: list[ProcessStepItem] = Field(min_length=3, max_length=5)
    summary_note: str | None = Field(default=None, max_length=200)


class PricingTier(StrictBlockModel):
    name: str = Field(min_length=1, max_length=80)
    badge_text: str | None = Field(default=None, max_length=40)
    price_label: str = Field(min_length=1, max_length=80)
    duration: str = Field(default="", max_length=80)
    is_highlighted: bool = False
    features: list[str] = Field(min_length=1, max_length=12)
    cta_text: str = Field(min_length=1, max_length=80)


class PricingBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=360)
    currency: str = Field(default="грн", max_length=16)
    tiers: list[PricingTier] = Field(min_length=1, max_length=3)
    guarantee_note: str | None = Field(default=None, max_length=260)


class CaseItem(StrictBlockModel):
    niche: str = Field(min_length=2, max_length=140)
    platform: str | None = Field(default=None, max_length=60)
    duration: str | None = Field(default=None, max_length=60)
    before: str = Field(min_length=5, max_length=450)
    after: str = Field(min_length=5, max_length=450)
    metric_badge: str = Field(min_length=1, max_length=80)


class CasesBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    items: list[CaseItem] = Field(min_length=1, max_length=6)


class StatCardItem(StrictBlockModel):
    value: str = Field(min_length=1, max_length=36)
    label: str = Field(min_length=2, max_length=100)
    note: str | None = Field(default=None, max_length=120)


class StatsBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    items: list[StatCardItem] = Field(min_length=2, max_length=4)
    logos: list[str] = Field(default_factory=list, max_length=10)


class TestimonialItem(StrictBlockModel):
    author_name: str = Field(min_length=2, max_length=100)
    role_or_niche: str = Field(min_length=2, max_length=120)
    quote: str = Field(min_length=10, max_length=600)
    result_badge: str | None = Field(default=None, max_length=80)
    rating: int = Field(default=5, ge=1, le=5)
    avatar_initials: str | None = Field(default=None, max_length=4)


class TestimonialsBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    items: list[TestimonialItem] = Field(min_length=1, max_length=6)


class GuaranteeItem(StrictBlockModel):
    icon: str = Field(default="shield-check", min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=140)
    description: str = Field(min_length=5, max_length=360)


class GuaranteesBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    items: list[GuaranteeItem] = Field(min_length=2, max_length=6)


class AboutAuthorBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    name: str = Field(min_length=2, max_length=120)
    role: str | None = Field(default=None, max_length=120)
    experience_badge: str = Field(min_length=2, max_length=120)
    bio: str = Field(min_length=10, max_length=800)
    photo_url: str | None = Field(default=None, max_length=300)
    telegram_url: str | None = Field(default=None, max_length=300)
    highlights: list[str] = Field(default_factory=list, max_length=6)


class FaqItem(StrictBlockModel):
    question: str = Field(min_length=3, max_length=240)
    answer: str = Field(min_length=5, max_length=1000)


class FaqBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=320)
    items: list[FaqItem] = Field(min_length=1, max_length=15)


class CtaFormBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=200)
    subtitle: str = Field(default="", max_length=360)
    submit_text: str = Field(min_length=1, max_length=80)
    show_site_url_field: bool = True
    telegram_url: str | None = Field(default=None, max_length=300)
    next_steps: list[str] = Field(default_factory=list, max_length=4)
    response_guarantee: str | None = Field(default=None, max_length=180)


class ComparisonOption(StrictBlockModel):
    name: str = Field(min_length=1, max_length=60)
    caption: str | None = Field(default=None, max_length=80)
    is_highlighted: bool = False


class ComparisonCell(StrictBlockModel):
    text: str = Field(min_length=1, max_length=120)
    tone: Literal["good", "bad", "neutral"] = "neutral"


class ComparisonRow(StrictBlockModel):
    label: str = Field(min_length=1, max_length=80)
    cells: list[ComparisonCell] = Field(min_length=2, max_length=4)


class ComparisonBlock(StrictBlockModel):
    eyebrow: str | None = Field(default=None, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    subtitle: str = Field(default="", max_length=360)
    options: list[ComparisonOption] = Field(min_length=2, max_length=4)
    rows: list[ComparisonRow] = Field(min_length=2, max_length=10)
    cta_text: str | None = Field(default=None, max_length=80)
    cta_href: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _cells_match_options(self) -> "ComparisonBlock":
        expected = len(self.options)
        for row in self.rows:
            if len(row.cells) != expected:
                raise ValueError(
                    f"Row {row.label!r} has {len(row.cells)} cells, expected {expected}"
                )
        return self


class CtaStripBlock(StrictBlockModel):
    variant: Literal["brand", "urgent"] = "brand"
    eyebrow: str | None = Field(default=None, max_length=80)
    title: str = Field(min_length=2, max_length=180)
    text: str = Field(default="", max_length=360)
    button_text: str = Field(min_length=1, max_length=80)
    button_href: str = Field(default="#cta-form", min_length=1, max_length=300)
    show_telegram: bool = True


@dataclass(frozen=True)
class BlockDefinition:
    block_type: str
    schema_cls: type[StrictBlockModel]
    template_path: str
    label_uk: str
    icon: str


BLOCK_REGISTRY: dict[str, BlockDefinition] = {
    "hero": BlockDefinition(
        block_type="hero",
        schema_cls=HeroBlock,
        template_path="blocks/hero.html",
        label_uk="Перший екран (Hero)",
        icon="sparkles",
    ),
    "stats": BlockDefinition(
        block_type="stats",
        schema_cls=StatsBlock,
        template_path="blocks/stats.html",
        label_uk="Цифри і платформи",
        icon="bar-chart",
    ),
    "pain_points": BlockDefinition(
        block_type="pain_points",
        schema_cls=PainPointsBlock,
        template_path="blocks/pain_points.html",
        label_uk="Болі та симптоми",
        icon="alert-circle",
    ),
    "ai_solution": BlockDefinition(
        block_type="ai_solution",
        schema_cls=AiSolutionBlock,
        template_path="blocks/ai_solution.html",
        label_uk="Рішення з ШІ + досвід",
        icon="cpu",
    ),
    "url_checker": BlockDefinition(
        block_type="url_checker",
        schema_cls=UrlCheckerBlock,
        template_path="blocks/url_checker.html",
        label_uk="Експрес-перевірка сайту",
        icon="activity",
    ),
    "process_steps": BlockDefinition(
        block_type="process_steps",
        schema_cls=ProcessStepsBlock,
        template_path="blocks/process_steps.html",
        label_uk="Кроки роботи",
        icon="list-checks",
    ),
    "pricing": BlockDefinition(
        block_type="pricing",
        schema_cls=PricingBlock,
        template_path="blocks/pricing.html",
        label_uk="Пакети та ціни",
        icon="tag",
    ),
    "guarantees": BlockDefinition(
        block_type="guarantees",
        schema_cls=GuaranteesBlock,
        template_path="blocks/guarantees.html",
        label_uk="Гарантії та безпека",
        icon="shield-check",
    ),
    "cases": BlockDefinition(
        block_type="cases",
        schema_cls=CasesBlock,
        template_path="blocks/cases.html",
        label_uk="Кейси Було → Стало",
        icon="trending-up",
    ),
    "testimonials": BlockDefinition(
        block_type="testimonials",
        schema_cls=TestimonialsBlock,
        template_path="blocks/testimonials.html",
        label_uk="Відгуки клієнтів",
        icon="message-square-quote",
    ),
    "about_author": BlockDefinition(
        block_type="about_author",
        schema_cls=AboutAuthorBlock,
        template_path="blocks/about_author.html",
        label_uk="Про інженера",
        icon="user-check",
    ),
    "comparison": BlockDefinition(
        block_type="comparison",
        schema_cls=ComparisonBlock,
        template_path="blocks/comparison.html",
        label_uk="Порівняльна таблиця",
        icon="columns",
    ),
    "cta_strip": BlockDefinition(
        block_type="cta_strip",
        schema_cls=CtaStripBlock,
        template_path="blocks/cta_strip.html",
        label_uk="Смуга з кнопкою / банер терміновості",
        icon="megaphone",
    ),
    "faq": BlockDefinition(
        block_type="faq",
        schema_cls=FaqBlock,
        template_path="blocks/faq.html",
        label_uk="Часті питання (FAQ)",
        icon="help-circle",
    ),
    "cta_form": BlockDefinition(
        block_type="cta_form",
        schema_cls=CtaFormBlock,
        template_path="blocks/cta_form.html",
        label_uk="Форма заявки (CTA)",
        icon="send",
    ),
}


def get_block_definition(block_type: str) -> BlockDefinition:
    if block_type not in BLOCK_REGISTRY:
        raise ValueError(f"Unknown block_type: {block_type!r}")
    return BLOCK_REGISTRY[block_type]


def validate_block_content(block_type: str, data: dict[str, Any]) -> StrictBlockModel:
    definition = get_block_definition(block_type)
    return definition.schema_cls.model_validate(data)
