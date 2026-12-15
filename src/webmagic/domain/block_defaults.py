from copy import deepcopy
from typing import Any

from webmagic.core.config import settings
from webmagic.services.seed_sales_blocks import BRAND_STRIP, HOME_COMPARISON

BLOCK_DEFAULT_CONTENT: dict[str, dict[str, Any]] = {
    "hero": {
        "badge": "WebMagic · 15+ років інженерії + ШІ",
        "headline": "Заголовок послуги під біль клієнта",
        "subheadline": (
            "Поясніть за 2 речення, як досвід 15+ років і ШІ вирішують цю задачу безболісно."
        ),
        "primary_cta_text": "Безкоштовна діагностика",
        "primary_cta_href": "#cta-form",
        "secondary_cta_text": "Написати в Telegram",
        "secondary_cta_href": settings.contact_telegram_url,
        "trust_bullets": [
            "Повний бекап до старту",
            "Фіксована ціна до початку робіт",
            "Прямий зв'язок з інженером",
        ],
        "theme": "dark",
        "price_hint": "від 2 500 грн · фіксована ціна до старту",
        # TODO: replace mock proof_items & stats with real verified metrics per landing
        "proof_badge": "Приклад діагностики",
        "proof_title": "Результат після точкового втручання",
        "proof_items": [
            {"label": "Швидкість (LCP)", "before": "4.8 с", "after": "1.2 с", "status": "ok"},
            {
                "label": "Безпека / SSL",
                "before": "Вразливість",
                "after": "Захищено",
                "status": "ok",
            },
            {
                "label": "Google PageSpeed",
                "before": "38 / 100",
                "after": "96 / 100",
                "status": "ok",
            },
        ],
        "stats": [
            {"value": "15+ років", "label": "інженерного досвіду"},
            {"value": "180+", "label": "врятованих сайтів (мок)"},
            {"value": "до 24 год", "label": "старт і діагностика"},
            {"value": "30 днів", "label": "гарантія на роботи"},
        ],
    },
    "pain_points": {
        "title": "Впізнаєте ситуацію?",
        "subtitle": "Ці проблеми здаються складними, але вирішуються точково без перебудови.",
        "items": [
            {
                "icon": "alert-circle",
                "title": "Перша типова біль клієнта",
                "description": "Короткий опис симптому простою мовою власника бізнесу.",
            },
            {
                "icon": "shield-alert",
                "title": "Друга типова біль клієнта",
                "description": "Як ця проблема заважає продажам або спокою команди.",
            },
        ],
    },
    "ai_solution": {
        "title": "Як ШІ + 15+ років досвіду вирішують це безболісно",
        "lead_text": "ШІ прискорює діагностику й рутину в рази, а інженер гарантує надійність.",
        "pillars": [
            {
                "title": "Точкова робота без знесення сайту",
                "description": "Зберігаємо робочі елементи та позиції у Google.",
            },
            {
                "title": "Прозорий план і чесна оцінка",
                "description": "Озвучуємо вартість і термін до початку робіт.",
            },
        ],
        "reassurance_note": "Перед кожною зміною робимо ізольовану резервну копію.",
    },
    "url_checker": {
        "title": "Перевірте ваш сайт за 10 секунд",
        "subtitle": "Швидкий звіт щодо SSL, швидкості та базових SEO-сигналів.",
        "placeholder": "https://vash-site.com.ua",
        "button_text": "Перевірити безкоштовно",
        "privacy_note": "Перевірка безпечна й не навантажує ваш сервер.",
    },
    "process_steps": {
        "title": "Як ми вирішимо вашу задачу за 3 спокійні кроки",
        "steps": [
            {
                "step_number": 1,
                "title": "Експрес-діагностика",
                "description": "Фіксуємо обсяг робіт, точну ціну та термін.",
            },
            {
                "step_number": 2,
                "title": "Бекап і виконання",
                "description": "Робимо резервну копію та акуратно впроваджуємо рішення.",
            },
            {
                "step_number": 3,
                "title": "Перевірка і гарантія",
                "description": "Тестуємо ключові сценарії та передаємо короткий звіт.",
            },
        ],
    },
    "pricing": {
        "title": "Прозорі пакети послуг",
        "subtitle": "Точну вартість фіксуємо після короткої безкоштовної діагностики.",
        "currency": "грн",
        "tiers": [
            {
                "name": "Базовий",
                "price_label": "від 2 500 грн",
                "duration": "1–2 дні",
                "is_highlighted": False,
                "features": ["Повний бекап", "Вирішення основної задачі", "Звіт"],
                "cta_text": "Обрати Базовий",
            },
            {
                "name": "Оптимальний",
                "price_label": "від 4 500 грн",
                "duration": "2–3 дні",
                "is_highlighted": True,
                "features": [
                    "Усе з Базового",
                    "Додаткова оптимізація і захист",
                    "Гарантія 30 днів",
                ],
                "cta_text": "Обрати Оптимальний",
            },
        ],
    },
    "cases": {
        "eyebrow": "Реальні результати",
        "title": "Приклади «Було → Стало»",
        "subtitle": "Точкові інженерні рішення без повної переробки сайту.",
        "items": [
            {
                "niche": "Локальний бізнес / інтернет-магазин",
                "platform": "OpenCart",
                "duration": "9 годин",
                "before": "Опис проблеми до звернення.",
                "after": "Спокійний вимірюваний результат після роботи.",
                "metric_badge": "За 1 день",
            }
        ],
    },
    # TODO: replace mock stats, testimonials, guarantees with real verified metrics/reviews
    "stats": {
        "eyebrow": "Факти і платформи",
        "title": "Досвід, що економить ваш час і бюджет",
        "subtitle": "Орієнтовні показники та екосистема, з якою працюємо щодня.",
        "items": [
            {"value": "15+ років", "label": "веб-інженерії", "note": "Python, PHP, Linux"},
            {"value": "180+", "label": "виконаних задач (мок)", "note": "лікування та аудит"},
            {"value": "24 год", "label": "середній старт", "note": "план дій у день звернення"},
            {"value": "30 днів", "label": "гарантія", "note": "на кожну роботу"},
        ],
        "logos": [
            "WordPress",
            "OpenCart",
            "WooCommerce",
            "Tilda → Web",
            "Laravel",
            "Python / FastAPI",
            "Docker & VPS",
            "Cloudflare",
        ],
    },
    "testimonials": {
        "eyebrow": "Відгуки клієнтів (мок)",
        "title": "Що кажуть власники бізнесу після співпраці",
        "subtitle": "Тимчасові мок-відгуки — замінимо на реальні кейси з іменами.",
        "items": [
            {
                "author_name": "Олександр К.",
                "role_or_niche": "Магазин автозапчастин (OpenCart)",
                "quote": (
                    "Реклама в Google зупинилась через редиректи на спам. Попередні підрядники "
                    "пропонували переробляти сайт за 2000$. Тут вичистили за вечір, усе працює."
                ),
                "result_badge": "Очищено за 9 годин",
                "rating": 5,
                "avatar_initials": "ОК",
            },
            {
                "author_name": "Ірина М.",
                "role_or_niche": "Медична клініка (WordPress)",
                "quote": (
                    "Після аудиту прибрали всього 4 важкі плагіни і налаштували кеш — сайт став "
                    "відкриватися миттєво, а заявки з телефону зросли вже першого тижня."
                ),
                "result_badge": "LCP 4.6 с → 1.1 с",
                "rating": 5,
                "avatar_initials": "ІМ",
            },
            {
                "author_name": "Дмитро В.",
                "role_or_niche": "Сервісна компанія (міграція з Tilda)",
                "quote": (
                    "Перенесли 38 сторінок на власний сервер без втрати жодної позиції в Google. "
                    "Тепер не платимо щомісячну оренду конструктора."
                ),
                "result_badge": "0 втрат трафіку",
                "rating": 5,
                "avatar_initials": "ДВ",
            },
        ],
    },
    "guarantees": {
        "eyebrow": "Безпека угоди",
        "title": "Працюємо так, щоб ви не ризикували сайтом і грошима",
        "subtitle": "Чіткі правила перед початком будь-якої задачі.",
        "items": [
            {
                "icon": "database-backup",
                "title": "Повний бекап до першої правки",
                "description": (
                    "Файли і база даних зберігаються ізольовано — завжди можна повернутися "
                    "в нульову точку."
                ),
            },
            {
                "icon": "wallet",
                "title": "Фіксована ціна до старту",
                "description": (
                    "Оцінюємо обсяг на діагностиці і фіксуємо суму. Жодних сюрпризів на фініші."
                ),
            },
            {
                "icon": "shield-check",
                "title": "Гарантія 30 днів після здачі",
                "description": (
                    "Якщо проблема повернеться або знайдеться недолік по нашій роботі — "
                    "виправимо безкоштовно."
                ),
            },
            {
                "icon": "lock",
                "title": "Прямий контакт, без посередників",
                "description": (
                    "З вами спілкується інженер, який безпосередньо працює з кодом і сервером."
                ),
            },
        ],
    },
    "about_author": {
        "eyebrow": "Без посередників",
        "title": "Хто працюватиме з вашим сайтом",
        "name": "Володимир, засновник WebMagic",
        "role": "Senior-інженер · Архітектура, безпека та AI-автоматизація",
        "experience_badge": "15+ років у створенні веб-систем на Python",
        "bio": (
            "Працюю напряму без посередників. Поєдную 15+ років інженерного досвіду "
            "із сучасним ШІ для швидких та надійних рішень."
        ),
        "photo_url": None,
        "telegram_url": settings.contact_telegram_url,
        "highlights": ["15+ років досвіду", "Прямий зв'язок у Telegram", "Гарантія на роботи"],
    },
    "comparison": HOME_COMPARISON,
    "cta_strip": BRAND_STRIP,
    "faq": {
        "eyebrow": "Відповіді на сумніви",
        "title": "Часті питання",
        "items": [
            {
                "question": "Чи безпечно це для мого поточного сайту та позицій у Google?",
                "answer": (
                    "Так. Перед початком робіт створюємо повний бекап і зберігаємо структуру URL."
                ),
            }
        ],
    },
    "cta_form": {
        "eyebrow": "Безкоштовний старт",
        "title": "Опишіть задачу — отримайте план дій за 15–60 хвилин",
        "subtitle": "Залиште ім'я та контакт — решту уточнимо у зручному месенджері.",
        "submit_text": "Отримати план дій безкоштовно",
        "show_site_url_field": True,
        "telegram_url": settings.contact_telegram_url,
        "next_steps": [
            "Безкоштовно оглядаємо ваш сайт або симптоми проблеми",
            "Називаємо точну причину, фіксовану ціну та термін виконання",
            "Ви приймаєте рішення — без тиску та нав'язаних послуг",
        ],
        "response_guarantee": "Особиста відповідь інженера у робочий час за 15–60 хв",
    },
}


def get_default_block_content(block_type: str) -> dict[str, Any]:
    if block_type not in BLOCK_DEFAULT_CONTENT:
        raise ValueError(f"No default content registered for block_type={block_type!r}")
    return deepcopy(BLOCK_DEFAULT_CONTENT[block_type])
