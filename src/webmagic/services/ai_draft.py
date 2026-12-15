import json
import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.domain.blocks import validate_block_content
from webmagic.domain.models import Page, PageBlock, ReusableComponent
from webmagic.services.ai_providers import (
    AiJsonProvider,
    AiProviderError,
    get_configured_provider,
)

UK_TRANSLIT: dict[str, str] = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "h",
    "ґ": "g",
    "д": "d",
    "е": "e",
    "є": "ye",
    "ж": "zh",
    "з": "z",
    "и": "y",
    "і": "i",
    "ї": "yi",
    "й": "j",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ь": "",
    "ю": "yu",
    "я": "ya",
    "ы": "y",
    "э": "e",
    "ё": "yo",
    "ъ": "",
}

WEBMAGIC_SYSTEM_PROMPT = """Ти — головний інженер-копірайтер платформи WebMagic (webmagic.tech).
Автор сервісу — Python/Web інженер із 15+ роками досвіду, який використовує сучасний ШІ, щоб
вирішувати технічні проблеми сайтів МСБ за 24–72 години без переробки з нуля.

Тон комунікації (ОБОВ'ЯЗКОВО):
- Впевнений, предметний, орієнтований на конверсію («Біль → Результат → Гарантія»).
- У заголовках: конкретна вигода + термін або ціна «від». Без води й загальних фраз.
- Пояснюй простою мовою власника бізнесу, чому НЕ потрібно переписувати сайт за $3 000.
- Підкреслюй гарантії: фіксована ціна до старту, повний бекап до першої правки, гарантія 30 днів.
- У FAQ закривай заперечення («дані/SEO», «дорого чи переробка», «якщо проблема повернеться»).

Поверни ЛИШЕ валідний JSON-об'єкт точно такої структури:
{
  "slug": "latin-lowercase-slug",
  "internal_title": "Коротка назва для адмінки",
  "h1": "Головний заголовок сторінки",
  "seo_title": "SEO title 45-65 символів | WebMagic",
  "seo_description": "SEO description 120-160 символів",
  "blocks": [
    {"block_type": "hero", "anchor_id": "top", "content": {...}},
    {"block_type": "pain_points", "anchor_id": "symptoms", "content": {...}},
    {"block_type": "ai_solution", "anchor_id": "solution", "content": {...}},
    {"block_type": "url_checker", "anchor_id": "url-checker", "content": {...}},
    {"block_type": "process_steps", "anchor_id": "process", "content": {...}},
    {"block_type": "pricing", "anchor_id": "pricing", "content": {...}},
    {"block_type": "faq", "anchor_id": "faq", "content": {...}},
    {"block_type": "cta_form", "anchor_id": "cta-form", "content": {...}}
  ]
}
Не додавай зайвих ключів у content блоків."""


class AiDraftError(ValueError):
    """Raised when AI draft generation or validation fails."""


class AiDraftRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    business_pain: str = Field(min_length=10, max_length=1000)
    target_audience: str = Field(min_length=3, max_length=300)
    seo_keywords: list[str] = Field(default_factory=list, max_length=15)
    price_hint: str = Field(default="від 2 500 грн", max_length=80)
    category: Literal["rescue", "audit", "migration", "dev", "ai", "support"] = "dev"
    locale: Literal["uk", "en"] = "uk"
    desired_slug: str | None = Field(default=None, max_length=120)
    use_local_template: bool = False


class GeneratedBlockSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_type: str
    anchor_id: str | None = None
    content: dict[str, Any]


class GeneratedLandingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    slug: str = Field(min_length=2, max_length=140)
    internal_title: str = Field(min_length=2, max_length=200)
    h1: str = Field(min_length=5, max_length=200)
    seo_title: str = Field(min_length=10, max_length=120)
    seo_description: str = Field(min_length=20, max_length=320)
    schema_service_json: dict[str, Any] | None = None
    blocks: list[GeneratedBlockSpec] = Field(min_length=3, max_length=15)


def slugify_uk(text: str) -> str:
    lowered = text.strip().lower()
    translit = "".join(UK_TRANSLIT.get(ch, ch) for ch in lowered)
    slug = re.sub(r"[^a-z0-9]+", "-", translit).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:80] or "new-landing"


def _build_local_template_payload(req: AiDraftRequest) -> dict[str, Any]:
    short_topic = req.business_pain.split(".")[0].strip()
    if len(short_topic) > 95:
        short_topic = short_topic[:92].rsplit(" ", 1)[0] + "…"

    slug = slugify_uk(req.desired_slug or short_topic)
    primary_kw = req.seo_keywords[0] if req.seo_keywords else short_topic
    h1 = short_topic if len(short_topic) >= 18 else f"{short_topic} — безболісне рішення з ШІ"
    seo_title = f"{primary_kw[:48]} — рішення без стресу | WebMagic"[:118]
    seo_description = (
        f"Допомагаємо {req.target_audience.lower()} вирішити задачу «{short_topic[:75]}» "
        f"швидко, безпечно і без перебудови сайту з нуля. {req.price_hint}."
    )[:310]

    return {
        "slug": slug,
        "internal_title": f"AI-чернетка: {short_topic[:80]}",
        "h1": h1[:195],
        "seo_title": seo_title,
        "seo_description": seo_description,
        "schema_service_json": {"serviceType": primary_kw[:80]},
        "blocks": [
            {
                "block_type": "hero",
                "anchor_id": "top",
                "content": {
                    "badge": "WebMagic · 15+ років досвіду + ШІ · Результат із гарантією",
                    "headline": h1[:215],
                    "subheadline": (
                        f"Спеціально для {req.target_audience.lower()}: знаходимо першопричину "
                        "за допомогою ШІ та вирішуємо задачу без дорогої перебудови всього сайту "
                        "— з бекапом і фіксованою ціною до старту."
                    ),
                    "primary_cta_text": "Перевірити сайт безкоштовно",
                    "primary_cta_href": "#url-checker",
                    "secondary_cta_text": "Написати в Telegram",
                    "secondary_cta_href": settings.contact_telegram_url,
                    "trust_bullets": [
                        "Повний бекап до початку змін",
                        f"Фіксована ціна до старту ({req.price_hint})",
                        "Гарантія 30 днів на виконані роботи",
                    ],
                    "theme": "dark",
                    "price_hint": f"{req.price_hint} · діагностика і план за 24 год",
                    "proof_badge": "Приклад результату (чернетка)",
                    "proof_title": "Орієнтовний ефект після точкового втручання",
                    "proof_items": [
                        {
                            "label": "Швидкість (LCP)",
                            "before": "4.6 с",
                            "after": "1.2 с",
                            "status": "ok",
                        },
                        {
                            "label": "Стабільність і SEO",
                            "before": "Є помилки",
                            "after": "100% в нормі",
                            "status": "ok",
                        },
                    ],
                    "stats": [
                        {"value": "15+ років", "label": "інженерного досвіду"},
                        {"value": "24 год", "label": "старт і фіксація ціни"},
                        {"value": "100%", "label": "бекап до першої правки"},
                        {"value": "30 днів", "label": "гарантія на роботи"},
                    ],
                },
            },
            {
                "block_type": "pain_points",
                "anchor_id": "symptoms",
                "content": {
                    "eyebrow": "Впізнаєте симптоми?",
                    "title": "Знайома ситуація?",
                    "subtitle": (
                        "Не поспішайте робити болючу перебудову з нуля — більшість таких проблем "
                        "вирішуються точково й спокійно."
                    ),
                    "items": [
                        {
                            "icon": "alert-circle",
                            "title": "Проблема забирає час і продажі",
                            "description": req.business_pain[:380],
                        },
                        {
                            "icon": "shield-alert",
                            "title": "Агенції пропонують «переписати все заново»",
                            "description": (
                                "Замість тижнів очікування і великих бюджетів потрібне точне "
                                "інженерне рішення, яке збереже ваш робочий фундамент."
                            ),
                        },
                        {
                            "icon": "clock",
                            "title": "Страшно втратити дані або позиції в Google",
                            "description": (
                                "Без бекапів і коректних редиректів будь-яка правка здається "
                                "ризикованою. Ми прибираємо цей ризик на першому ж кроці."
                            ),
                        },
                    ],
                },
            },
            {
                "block_type": "ai_solution",
                "anchor_id": "solution",
                "content": {
                    "title": "Чому з ШІ + 15+ роками досвіду це буде легким рішенням",
                    "lead_text": (
                        "Штучний інтелект прибирає рутину й миттєво знаходить вузькі місця, "
                        "а інженер із 15+ роками досвіду перевіряє кожну зміну вручну."
                    ),
                    "pillars": [
                        {
                            "title": "Швидка діагностика без води",
                            "description": (
                                "За 24 години отримуєте чітку картину, фіксовану вартість "
                                "і зрозумілий план дій людською мовою."
                            ),
                        },
                        {
                            "title": "Точкова модернізація замість знесення",
                            "description": (
                                "Вирішуємо саме вашу біль, зберігаючи замовлення, контент "
                                "та напрацьоване SEO."
                            ),
                        },
                        {
                            "title": "Ізольована перевірка перед запуском",
                            "description": (
                                "Спочатку тестуємо на резервній копії, і лише потім оновлюємо "
                                "бойовий сайт."
                            ),
                        },
                    ],
                    "reassurance_note": (
                        "Ви завжди бачите зрозумілий план до старту і контролюєте кожен крок."
                    ),
                },
            },
            {
                "block_type": "url_checker",
                "anchor_id": "url-checker",
                "content": {
                    "title": "Швидка експрес-перевірка вашого сайту",
                    "subtitle": (
                        "Введіть адресу сайту — за 10 секунд покажемо стан SSL, швидкість "
                        "відповіді та базові SEO-сигнали."
                    ),
                    "placeholder": "https://vash-site.com.ua",
                    "button_text": "Перевірити безкоштовно",
                    "privacy_note": "Перевірка абсолютно безпечна і не змінює жодних файлів.",
                },
            },
            {
                "block_type": "process_steps",
                "anchor_id": "process",
                "content": {
                    "title": "3 спокійні кроки до результату",
                    "steps": [
                        {
                            "step_number": 1,
                            "title": "Безкоштовна оцінка та фіксація ціни",
                            "description": (
                                "Аналізуємо ситуацію та погоджуємо точний бюджет і терміни."
                            ),
                        },
                        {
                            "step_number": 2,
                            "title": "Бекап і точкове вирішення",
                            "description": (
                                "Створюємо резервну копію та виконуємо узгоджені технічні роботи."
                            ),
                        },
                        {
                            "step_number": 3,
                            "title": "Перевірка, звіт і підтримка",
                            "description": (
                                "Тестуємо ключові сценарії клієнта та передаємо зрозумілий звіт."
                            ),
                        },
                    ],
                },
            },
            {
                "block_type": "pricing",
                "anchor_id": "pricing",
                "content": {
                    "eyebrow": "Прозорі тарифи",
                    "title": "Прозорі пакети без прихованих доплат",
                    "subtitle": "Точну вартість фіксуємо після короткої безкоштовної діагностики.",
                    "currency": "грн",
                    "guarantee_note": (
                        "Фіксована ціна до старту · Повний бекап перед змінами · Гарантія 30 днів"
                    ),
                    "tiers": [
                        {
                            "name": "Базовий старт",
                            "price_label": req.price_hint,
                            "duration": "1–2 дні",
                            "is_highlighted": False,
                            "features": [
                                "Повний бекап перед роботою",
                                "Точкове вирішення основної проблеми",
                                "Короткий звіт і рекомендації",
                            ],
                            "cta_text": "Обрати Базовий",
                        },
                        {
                            "name": "Оптимальний",
                            "badge_text": "Найпопулярніший",
                            "price_label": "індивідуально після оцінки",
                            "duration": "2–4 дні",
                            "is_highlighted": True,
                            "features": [
                                "Усе з пакету «Базовий старт»",
                                "Оптимізація швидкості та базовий захист",
                                "Перевірка SEO-тегів та 301-редиректів",
                                "30 днів гарантійної підтримки",
                            ],
                            "cta_text": "Обрати Оптимальний",
                        },
                    ],
                },
            },
            {
                "block_type": "faq",
                "anchor_id": "faq",
                "content": {
                    "eyebrow": "Часті питання",
                    "title": "Часті питання",
                    "items": [
                        {
                            "question": "Чи не зникнуть дані або позиції сайту в Google?",
                            "answer": (
                                "Ні. Перед початком будь-яких робіт ми створюємо повну резервну "
                                "копію, а структуру URL зберігаємо або страхуємо 301-редиректами."
                            ),
                        },
                        {
                            "question": "Чи потрібно буде повністю переробляти сайт?",
                            "answer": (
                                "У більшості випадків — ні. Ми працюємо точково з реальною "
                                "причиною проблеми, економлячи ваш бюджет і час."
                            ),
                        },
                        {
                            "question": "Що якщо після завершення робіт проблема повернеться?",
                            "answer": (
                                "Діє 30-денна гарантія: якщо недолік повториться "
                                "по нашій частині — виправимо безкоштовно."
                            ),
                        },
                    ],
                },
            },
            {
                "block_type": "cta_form",
                "anchor_id": "cta-form",
                "content": {
                    "eyebrow": "Безкоштовний старт",
                    "title": "Отримайте діагноз і точну вартість за 15–60 хвилин",
                    "subtitle": "Залиште ім'я та контакт — решту уточнимо у зручному месенджері.",
                    "submit_text": "Отримати безкоштовну оцінку",
                    "show_site_url_field": True,
                    "telegram_url": settings.contact_telegram_url,
                    "next_steps": [
                        "Оглядаємо вашу ситуацію або сайт без втручання",
                        "Називаємо причину, фіксовану ціну та термін",
                        "Ви приймаєте рішення — без тиску та спаму",
                    ],
                    "response_guarantee": "Відповідь інженера у робочий час за 15–60 хв",
                },
            },
        ],
    }


def _build_user_prompt(req: AiDraftRequest) -> str:
    schema_hint = {
        "hero": (
            "badge, headline, subheadline, primary_cta_text, primary_cta_href, "
            "secondary_cta_text, secondary_cta_href, trust_bullets (list[str]), "
            "price_hint (optional)"
        ),
        "pain_points": (
            "eyebrow (optional), title, subtitle, items (2..6 of {icon, title, description})"
        ),
        "ai_solution": (
            "eyebrow (optional), title, lead_text, pillars (1..6 of {title, description}), "
            "reassurance_note"
        ),
        "url_checker": "title, subtitle, placeholder, button_text, privacy_note",
        "process_steps": (
            "eyebrow (optional), title, steps (3..5 of {step_number, title, description})"
        ),
        "pricing": (
            "eyebrow (optional), title, subtitle, currency, guarantee_note (optional), "
            "tiers (1..3 of {name, badge_text, price_label, duration, is_highlighted, "
            "features, cta_text})"
        ),
        "faq": "eyebrow (optional), title, items (1..10 of {question, answer})",
        "cta_form": (
            "eyebrow (optional), title, subtitle, submit_text, show_site_url_field (bool), "
            "telegram_url, next_steps (list[str]), response_guarantee"
        ),
    }
    keywords_str = ", ".join(req.seo_keywords) if req.seo_keywords else "підбери сам"
    schema_json = json.dumps(schema_hint, ensure_ascii=False, indent=2)
    return (
        f"Мова лендінгу: {req.locale}\n"
        f"Категорія: {req.category}\n"
        f"Біль клієнта: {req.business_pain}\n"
        f"Цільова аудиторія: {req.target_audience}\n"
        f"Ключові SEO-запити: {keywords_str}\n"
        f"Орієнтир ціни: {req.price_hint}\n"
        f"Бажаний slug: {req.desired_slug or 'згенеруй латиницею'}\n"
        f"Контакт Telegram: {settings.contact_telegram_url}\n\n"
        f"Точні поля для content кожного блоку:\n{schema_json}"
    )


async def _ensure_unique_slug(db: AsyncSession, locale: str, raw_slug: str) -> str:
    base = slugify_uk(raw_slug)
    candidate = base
    suffix = 2
    while (
        await db.execute(select(Page.id).where(Page.locale == locale, Page.slug == candidate))
    ).scalar_one_or_none() is not None:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


async def generate_landing_draft(
    db: AsyncSession,
    req: AiDraftRequest,
    provider: AiJsonProvider | None = None,
) -> Page:
    # 1. Obtain structured JSON payload
    if req.use_local_template or (
        provider is None and settings.ai_provider.strip().lower() == "local"
    ):
        raw_payload = _build_local_template_payload(req)
    else:
        try:
            active_provider = provider or get_configured_provider()
            raw_payload = await active_provider.generate_json(
                system_prompt=WEBMAGIC_SYSTEM_PROMPT,
                user_prompt=_build_user_prompt(req),
            )
        except AiProviderError as exc:
            raise AiDraftError(str(exc)) from exc

    # 2. Strictly validate landing metadata AND every block against SPEC-002 before DB writes
    try:
        draft = GeneratedLandingDraft.model_validate(raw_payload)
        validated_blocks: list[tuple[str, str | None, dict[str, Any]]] = []
        for block in draft.blocks:
            validated_model = validate_block_content(block.block_type, block.content)
            validated_blocks.append(
                (block.block_type, block.anchor_id, validated_model.model_dump())
            )
    except (ValidationError, ValueError) as exc:
        raise AiDraftError(f"Згенерована чернетка не пройшла валідацію схеми: {exc}") from exc

    # 3. Guarantee unique valid slug
    desired = (
        req.desired_slug.strip() if req.desired_slug and req.desired_slug.strip() else draft.slug
    )
    unique_slug = await _ensure_unique_slug(db, req.locale, desired)

    # 4. Persist Page ALWAYS as status='draft' (SPEC-006 hard invariant)
    page = Page(
        slug=unique_slug,
        locale=req.locale,
        page_type="landing",
        category=req.category,
        status="draft",
        internal_title=draft.internal_title,
        h1=draft.h1,
        seo_title=draft.seo_title,
        seo_description=draft.seo_description,
        seo_robots="index,follow",
        schema_service_json=draft.schema_service_json,
        sitemap_priority=Decimal("0.8"),
        published_at=None,
    )
    db.add(page)
    await db.flush()

    # 5. Auto-attach reusable about_author component if available and not already present
    author_key = f"about_author_{req.locale}"
    author_comp = (
        await db.execute(select(ReusableComponent).where(ReusableComponent.key == author_key))
    ).scalar_one_or_none()
    has_author = any(b_type == "about_author" for b_type, _, _ in validated_blocks)

    final_blocks: list[tuple[str, str | None, dict[str, Any], ReusableComponent | None]] = []
    inserted_author = False
    for b_type, anchor, content in validated_blocks:
        if author_comp is not None and not has_author and not inserted_author and b_type == "faq":
            final_blocks.append(("about_author", "about", {}, author_comp))
            inserted_author = True
        final_blocks.append((b_type, anchor, content, None))

    if author_comp is not None and not has_author and not inserted_author:
        final_blocks.append(("about_author", "about", {}, author_comp))

    for idx, (b_type, anchor, content, comp) in enumerate(final_blocks):
        db.add(
            PageBlock(
                page_id=page.id,
                block_type=b_type,
                reusable_component_id=comp.id if comp is not None else None,
                anchor_id=anchor,
                sort_order=idx,
                is_visible=True,
                content_json=content,
            )
        )

    await db.commit()
    await db.refresh(page)
    return page
