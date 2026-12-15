from copy import deepcopy
from typing import Any

from webmagic.core.config import settings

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
        "title": "Приклади «Було → Стало»",
        "items": [
            {
                "niche": "Локальний бізнес / інтернет-магазин",
                "before": "Опис проблеми до звернення.",
                "after": "Спокійний вимірюваний результат після роботи.",
                "metric_badge": "За 1 день",
            }
        ],
    },
    "about_author": {
        "title": "Хто працюватиме з вашим сайтом",
        "name": "Володимир, засновник WebMagic",
        "experience_badge": "15+ років у створенні веб-систем на Python",
        "bio": (
            "Працюю напряму без посередників. Поєдную 15+ років інженерного досвіду "
            "із сучасним ШІ для швидких та надійних рішень."
        ),
        "photo_url": None,
        "highlights": ["15+ років досвіду", "Прямий зв'язок у Telegram", "Гарантія на роботи"],
    },
    "faq": {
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
        "title": "Опишіть задачу у 2 реченнях — підкажу найлегший шлях",
        "subtitle": "Відповідаю особисто у робочий час протягом 1–2 годин.",
        "submit_text": "Отримати план дій",
        "show_site_url_field": True,
        "telegram_url": settings.contact_telegram_url,
    },
}


def get_default_block_content(block_type: str) -> dict[str, Any]:
    if block_type not in BLOCK_DEFAULT_CONTENT:
        raise ValueError(f"No default content registered for block_type={block_type!r}")
    return deepcopy(BLOCK_DEFAULT_CONTENT[block_type])
