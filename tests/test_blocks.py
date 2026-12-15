import pytest
from bs4 import BeautifulSoup
from pydantic import ValidationError

from webmagic.domain.blocks import BLOCK_REGISTRY, validate_block_content
from webmagic.domain.schemas import PageCreateSchema
from webmagic.web.templating import templates

EXPECTED_BLOCK_TYPES = {
    "hero",
    "stats",
    "pain_points",
    "ai_solution",
    "url_checker",
    "process_steps",
    "pricing",
    "guarantees",
    "cases",
    "testimonials",
    "about_author",
    "faq",
    "cta_form",
    "comparison",
    "cta_strip",
}

XSS_SNIPPET = "<script>alert('xss')</script>"

VALID_SAMPLES: dict[str, dict[str, object]] = {
    "hero": {
        "badge": f"Badge {XSS_SNIPPET}",
        "headline": "Лікування сайтів від вірусів",
        "subheadline": "Швидко та спокійно вирішуємо проблему.",
        "primary_cta_text": "Перевірити сайт",
        "primary_cta_href": "#url-checker",
        "secondary_cta_text": "Telegram",
        "secondary_cta_href": "https://t.me/webmagic_tech",
        "trust_bullets": ["Бекап до старту"],
    },
    "pain_points": {
        "title": f"Знайомі болі? {XSS_SNIPPET}",
        "subtitle": "Ось що трапляється найчастіше.",
        "items": [
            {"icon": "shield-alert", "title": "Редирект", "description": "Перекидає на спам."},
            {
                "icon": "alert-circle",
                "title": "Повільно",
                "description": "Сторінки вантажаться 8 с.",
            },
        ],
    },
    "ai_solution": {
        "title": f"Як допомагає ШІ {XSS_SNIPPET}",
        "lead_text": "Поєднуємо швидкість ШІ та досвід інженера.",
        "pillars": [{"title": "Точково", "description": "Без перебудови з нуля."}],
        "reassurance_note": "Завжди робимо бекап.",
    },
    "url_checker": {
        "title": f"Перевірка сайту {XSS_SNIPPET}",
        "subtitle": "За 10 секунд.",
        "placeholder": "https://example.com",
        "button_text": "Перевірити",
        "privacy_note": "Без спаму.",
    },
    "process_steps": {
        "title": f"Кроки {XSS_SNIPPET}",
        "steps": [
            {"step_number": 1, "title": "Діагностика", "description": "Перевіряємо логи."},
            {"step_number": 2, "title": "Бекап", "description": "Зберігаємо копію."},
            {"step_number": 3, "title": "Лікування", "description": "Чистимо код."},
        ],
    },
    "pricing": {
        "title": f"Ціни {XSS_SNIPPET}",
        "subtitle": "Без прихованих доплат.",
        "currency": "грн",
        "tiers": [
            {
                "name": "Базовий",
                "price_label": "від 2 500 грн",
                "duration": "24 години",
                "is_highlighted": True,
                "features": ["Повний бекап"],
                "cta_text": "Обрати",
            }
        ],
    },
    "cases": {
        "title": f"Кейси {XSS_SNIPPET}",
        "items": [
            {
                "niche": "OpenCart магазин",
                "before": "Редиректи на казино.",
                "after": "Чистий код за 1 день.",
                "metric_badge": "9 годин",
            }
        ],
    },
    "stats": {
        "title": f"Цифри {XSS_SNIPPET}",
        "subtitle": "Короткий підзаголовок.",
        "items": [
            {"value": "15+ років", "label": "досвіду", "note": "Python & Linux"},
            {"value": "30 днів", "label": "гарантія", "note": "на роботи"},
        ],
        "logos": ["WordPress", "OpenCart"],
    },
    "testimonials": {
        "title": f"Відгуки {XSS_SNIPPET}",
        "subtitle": "Клієнти про нас.",
        "items": [
            {
                "author_name": "Олександр К.",
                "role_or_niche": "OpenCart магазин",
                "quote": "Все виправлено швидко і без втрати позицій.",
                "result_badge": "9 годин",
                "rating": 5,
                "avatar_initials": "ОК",
            }
        ],
    },
    "guarantees": {
        "title": f"Гарантії {XSS_SNIPPET}",
        "subtitle": "Без ризику.",
        "items": [
            {"icon": "database-backup", "title": "Бекап", "description": "Робимо до старту."},
            {"icon": "shield-check", "title": "Гарантія", "description": "30 днів після здачі."},
        ],
    },
    "about_author": {
        "title": f"Про інженера {XSS_SNIPPET}",
        "name": "Володимир",
        "experience_badge": "15+ років Python",
        "bio": "Системна веб-розробка та безболісна автоматизація з ШІ.",
        "photo_url": None,
        "highlights": ["Прямий контакт"],
    },
    "faq": {
        "title": f"Часті питання {XSS_SNIPPET}",
        "items": [
            {
                "question": "Чи не зникнуть дані?",
                "answer": "Ні, перед роботою робимо бекап.",
            }
        ],
    },
    "comparison": {
        "title": f"Порівняння {XSS_SNIPPET}",
        "options": [{"name": "WebMagic", "is_highlighted": True}, {"name": "Студія"}],
        "rows": [
            {
                "label": "Ціна",
                "cells": [
                    {"text": "від 2 000 грн", "tone": "good"},
                    {"text": "$3 000", "tone": "bad"},
                ],
            },
            {"label": "Термін", "cells": [{"text": "24 год"}, {"text": "Місяці"}]},
        ],
        "cta_text": "Оцінка",
    },
    "cta_strip": {
        "variant": "urgent",
        "eyebrow": "Терміново",
        "title": f"Сайт заражено? {XSS_SNIPPET}",
        "text": "Пишіть зараз.",
        "button_text": "Допомога",
    },
    "cta_form": {
        "title": f"Напишіть нам {XSS_SNIPPET}",
        "subtitle": "Відповідаю особисто.",
        "submit_text": "Надіслати",
        "show_site_url_field": True,
        "telegram_url": "https://t.me/webmagic_tech",
    },
}


def test_all_10_blocks_registered_spec_002_ac1() -> None:
    assert set(BLOCK_REGISTRY.keys()) == EXPECTED_BLOCK_TYPES


@pytest.mark.parametrize("block_type", sorted(EXPECTED_BLOCK_TYPES))
def test_blocks_forbid_extra_fields_spec_002_ac1(block_type: str) -> None:
    bad_payload = {**VALID_SAMPLES[block_type], "unexpected_ai_field": "junk"}
    with pytest.raises(ValidationError):
        validate_block_content(block_type, bad_payload)


def test_invalid_block_content_rejected_spec_002_ac2() -> None:
    with pytest.raises(ValidationError):
        validate_block_content("hero", {**VALID_SAMPLES["hero"], "headline": ""})

    with pytest.raises(ValidationError):
        validate_block_content("faq", {"title": "FAQ", "items": []})

    with pytest.raises(ValidationError):
        validate_block_content(
            "pain_points",
            {
                "title": "Only one",
                "items": [{"icon": "x", "title": "One", "description": "Too few items."}],
            },
        )

    with pytest.raises(ValueError, match="Unknown block_type"):
        validate_block_content("nonexistent", {})


@pytest.mark.parametrize("block_type", sorted(EXPECTED_BLOCK_TYPES))
def test_each_block_template_escapes_xss_and_respects_h1_spec_002_ac3(block_type: str) -> None:
    definition = BLOCK_REGISTRY[block_type]
    model = validate_block_content(block_type, VALID_SAMPLES[block_type])
    template = templates.env.get_template(definition.template_path)
    rendered = template.render(content=model, anchor_id="sec-test")

    assert "<script>alert('xss')</script>" not in rendered
    assert "&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;" in rendered

    soup = BeautifulSoup(rendered, "html.parser")
    h1_tags = soup.find_all("h1")
    if block_type == "hero":
        assert len(h1_tags) == 1
    else:
        assert len(h1_tags) == 0


@pytest.mark.parametrize(
    "bad_slug", ["WithCaps", "with space", "кирилиця", "bad/slash", "bad_under"]
)
def test_page_slug_validation_spec_001_ac2(bad_slug: str) -> None:
    with pytest.raises(ValidationError):
        PageCreateSchema(
            slug=bad_slug,
            internal_title="Test",
            h1="Test H1",
            seo_title="Test Title",
            seo_description="Test Description",
        )


def test_hero_extended_fields_and_light_theme() -> None:
    extended = validate_block_content(
        "hero",
        {
            **VALID_SAMPLES["hero"],
            "theme": "light",
            "price_hint": "від 2 500 грн",
            "proof_badge": "Приклад",
            "proof_title": "Результат за 12 год",
            "proof_items": [
                {"label": "LCP", "before": "4.5 с", "after": "1.1 с", "status": "ok"}
            ],
            "stats": [{"value": "15+ років", "label": "досвіду"}],
        },
    )
    rendered = templates.env.get_template("blocks/hero.html").render(
        content=extended, anchor_id="top"
    )
    assert "hero-light" in rendered
    assert "від 2 500 грн" in rendered
    assert "Результат за 12 год" in rendered
    assert "1.1 с" in rendered
    assert "15+ років" in rendered

    with pytest.raises(ValidationError):
        validate_block_content(
            "hero",
            {
                **VALID_SAMPLES["hero"],
                "proof_items": [
                    {"label": "LCP", "before": "4 с", "after": "1 с", "extra": "nope"}
                ],
            },
        )


def test_cta_form_renders_two_required_fields_and_optional_details() -> None:
    model = validate_block_content(
        "cta_form",
        {
            **VALID_SAMPLES["cta_form"],
            "eyebrow": "Старт",
            "next_steps": ["Крок 1", "Крок 2"],
            "response_guarantee": "Відповідь за 15 хв",
        },
    )
    rendered = templates.env.get_template("blocks/cta_form.html").render(
        content=model, anchor_id="cta-form"
    )
    soup = BeautifulSoup(rendered, "html.parser")
    required_inputs = soup.select("form[data-lead-form] [required]")
    assert len(required_inputs) == 2
    assert {el.get("name") for el in required_inputs} == {"client_name", "contact"}
    assert soup.select_one("#cta-extra-details") is not None
    assert "Відповідь за 15 хв" in rendered


def test_home_hub_places_services_right_after_hero() -> None:
    from types import SimpleNamespace

    seo = SimpleNamespace(
        locale="uk",
        og_locale="uk_UA",
        title="WebMagic",
        description="Desc",
        robots="index,follow",
        canonical_url="https://webmagic.tech/",
        og_image_url="https://webmagic.tech/static/images/og-default.svg",
        hreflang_links=[],
        json_ld_raw="{}",
    )
    page = SimpleNamespace(slug="", page_type="home", h1="Home H1")
    blocks = [
        SimpleNamespace(
            block_type="hero",
            anchor_id="top",
            template_path=BLOCK_REGISTRY["hero"].template_path,
            content=validate_block_content("hero", VALID_SAMPLES["hero"]),
        ),
        SimpleNamespace(
            block_type="cta_form",
            anchor_id="cta-form",
            template_path=BLOCK_REGISTRY["cta_form"].template_path,
            content=validate_block_content("cta_form", VALID_SAMPLES["cta_form"]),
        ),
    ]
    landings = [
        SimpleNamespace(
            slug="likuvannya-sajtiv-vid-virusiv",
            category="rescue",
            h1="Лікування сайтів від вірусів",
            seo_description="Опис лікування.",
            schema_service_json={"offers": {"lowPrice": "2500"}},
        ),
        SimpleNamespace(
            slug="audit-sajtu",
            category="audit",
            h1="Технічний аудит сайту",
            seo_description="Опис аудиту.",
            schema_service_json={"offers": {"lowPrice": "3500"}},
        ),
    ]
    rendered = templates.env.get_template("page.html").render(
        page=page,
        blocks=blocks,
        seo=seo,
        published_landings=landings,
        site_name="WebMagic",
        contact_telegram_url="https://t.me/webmagic_tech",
        contact_email="hello@webmagic.tech",
    )
    soup = BeautifulSoup(rendered, "html.parser")
    sections = soup.select("main > section")
    assert len(sections) == 3
    assert sections[0].get("id") == "top"
    assert sections[1].get("id") == "services"
    assert sections[2].get("id") == "cta-form"
    assert len(soup.select(".situation-card")) == 3  # 2 landings + custom card
    assert len(soup.find_all("h1")) == 1


def test_comparison_rejects_rows_with_wrong_cell_count() -> None:
    bad = {
        **VALID_SAMPLES["comparison"],
        "rows": [
            {"label": "Ціна", "cells": [{"text": "a"}, {"text": "b"}]},
            {"label": "Термін", "cells": [{"text": "a"}, {"text": "b"}, {"text": "c"}]},
        ],
    }
    with pytest.raises(ValidationError):
        validate_block_content("comparison", bad)


def test_default_content_valid_for_every_block_type() -> None:
    from webmagic.domain.block_defaults import get_default_block_content

    for block_type in BLOCK_REGISTRY:
        validate_block_content(block_type, get_default_block_content(block_type))


def test_cta_strip_inherits_previous_section_tone() -> None:
    from types import SimpleNamespace

    def block(block_type: str, anchor: str) -> SimpleNamespace:
        return SimpleNamespace(
            block_type=block_type,
            anchor_id=anchor,
            template_path=BLOCK_REGISTRY[block_type].template_path,
            content=validate_block_content(block_type, VALID_SAMPLES[block_type]),
        )

    blocks = [
        block("hero", "top"),
        block("pain_points", "symptoms"),  # light, page background
        block("faq", "faq"),  # light, white (alt)
        block("cta_strip", "help-now"),  # continues the white background
        block("comparison", "comparison"),  # back to page background
    ]
    page = SimpleNamespace(page_type="landing", slug="x", h1="X")
    seo = SimpleNamespace(
        locale="uk",
        title="T",
        description="D",
        robots="index,follow",
        canonical_url="https://example.com/x",
        hreflang_links=[],
        og_locale="uk_UA",
        og_image_url="https://example.com/og.png",
        json_ld_raw="{}",
    )
    rendered = templates.env.get_template("page.html").render(
        page=page,
        blocks=blocks,
        seo=seo,
        published_landings=[],
        site_name="WebMagic",
        contact_telegram_url="https://t.me/webmagic_tech",
        contact_email="hello@webmagic.tech",
    )
    soup = BeautifulSoup(rendered, "html.parser")
    classes = {s.get("id"): s.get("class") for s in soup.select("main > section")}
    assert "section-alt" not in classes["symptoms"]
    assert "section-alt" in classes["faq"]
    assert "section-alt" in classes["help-now"]
    assert "section-alt" not in classes["comparison"]
