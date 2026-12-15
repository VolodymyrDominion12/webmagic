"""Sales blocks added in the design refresh (stage 3).

Shared by the seed (fresh installs) and migration 0003 (existing databases), so both
produce the same content. Copy only restates offers already made elsewhere on the site
(fixed price before start, backup, 30-day guarantee, 24h diagnostics, direct engineer).
"""

from typing import Any

HOME_COMPARISON: dict[str, Any] = {
    "eyebrow": "Чесне порівняння",
    "title": "Чому точкове рішення вигідніше за переробку з нуля",
    "subtitle": ("Три типові шляхи, коли сайт зламався, гальмує або перестав приносити заявки."),
    "options": [
        {"name": "WebMagic", "caption": "Точкове інженерне рішення", "is_highlighted": True},
        {"name": "Переробка з нуля", "caption": "Новий сайт у студії"},
        {"name": "Випадковий виконавець", "caption": "Біржа або оголошення"},
    ],
    "rows": [
        {
            "label": "Вартість",
            "cells": [
                {"text": "від 2 000 грн, фіксується до старту", "tone": "good"},
                {"text": "від $3 000 за новий сайт", "tone": "bad"},
                {"text": "Часто зростає в процесі", "tone": "neutral"},
            ],
        },
        {
            "label": "Термін",
            "cells": [
                {"text": "Діагностика й план за 24 год", "tone": "good"},
                {"text": "Тижні або місяці", "tone": "bad"},
                {"text": "Непрогнозовано", "tone": "neutral"},
            ],
        },
        {
            "label": "Позиції в Google",
            "cells": [
                {"text": "Зберігаються: URL і контент на місці", "tone": "good"},
                {"text": "Ризик просідання після зміни структури", "tone": "bad"},
                {"text": "Залежить від виконавця", "tone": "neutral"},
            ],
        },
        {
            "label": "Бекап перед змінами",
            "cells": [
                {"text": "Завжди: файли та база даних", "tone": "good"},
                {"text": "Старий сайт просто замінюється", "tone": "neutral"},
                {"text": "Часто не роблять", "tone": "bad"},
            ],
        },
        {
            "label": "Гарантія",
            "cells": [
                {"text": "30 днів на виконані роботи", "tone": "good"},
                {"text": "Залежить від договору", "tone": "neutral"},
                {"text": "Зазвичай немає", "tone": "bad"},
            ],
        },
        {
            "label": "Хто виконує",
            "cells": [
                {"text": "Senior-інженер напряму", "tone": "good"},
                {"text": "Менеджер і команда", "tone": "neutral"},
                {"text": "Невідомо до старту", "tone": "bad"},
            ],
        },
    ],
    "cta_text": "Отримати безкоштовну оцінку",
    "cta_href": "#cta-form",
}

HOME_FAQ: dict[str, Any] = {
    "eyebrow": "Перед стартом",
    "title": "Відповіді на часті питання",
    "subtitle": "Коротко про ціну, терміни, безпеку та доступи.",
    "items": [
        {
            "question": "Скільки коштує робота і чи може ціна зрости?",
            "answer": (
                "Після безкоштовної діагностики називаємо вартість і термін. Сума фіксується "
                "до старту робіт — жодних сюрпризів на фініші."
            ),
        },
        {
            "question": "Як швидко ви можете почати?",
            "answer": (
                "Діагностику та план дій надаємо протягом 24 годин. Екстрені випадки — віруси "
                "та редиректи — зазвичай відновлюємо за 4–24 години."
            ),
        },
        {
            "question": "Що буде, якщо щось піде не так?",
            "answer": (
                "Перед першою правкою робимо повний бекап файлів і бази даних, тож завжди можна "
                "повернутися в нульову точку. На виконані роботи діє гарантія 30 днів."
            ),
        },
        {
            "question": "Чи не втрачу я позиції в Google?",
            "answer": (
                "Ми не перебудовуємо сайт з нуля: структура, URL і контент залишаються на місці. "
                "Під час перенесення налаштовуємо 301-редиректи, щоб зберегти позиції."
            ),
        },
        {
            "question": "З якими платформами ви працюєте?",
            "answer": (
                "WordPress, WooCommerce, OpenCart, Laravel, Python / FastAPI. Також переносимо "
                "сайти з Tilda та Wix на незалежну платформу."
            ),
        },
        {
            "question": "Які доступи потрібні для початку?",
            "answer": (
                "Достатньо доступу до хостингу або SSH/FTP та адмінки сайту. Після завершення "
                "робіт усі тимчасові паролі оновлюються."
            ),
        },
        {
            "question": "Чи потрібно мені розбиратися в технічних деталях?",
            "answer": (
                "Ні. Пояснюємо без складного жаргону, а після завершення надаємо зрозумілий "
                "список усіх виконаних дій."
            ),
        },
    ],
}

URGENT_STRIP: dict[str, Any] = {
    "variant": "urgent",
    "eyebrow": "Сайт заражено просто зараз?",
    "title": "Кожна година з вірусом — це втрачені замовлення й довіра Google",
    "text": (
        "Не чекайте, поки хостер заблокує акаунт або Google покаже червоний екран. "
        "Напишіть зараз — відповідаю особисто у робочий час протягом 15–60 хв."
    ),
    "button_text": "Терміново отримати допомогу →",
    "button_href": "#cta-form",
    "show_telegram": True,
}

BRAND_STRIP: dict[str, Any] = {
    "variant": "brand",
    "eyebrow": "Безкоштовна діагностика",
    "title": "Не впевнені, з чого почати?",
    "text": (
        "Опишіть симптоми або надішліть посилання на сайт — безкоштовно підкажемо "
        "найкоротший шлях без нав'язаних робіт."
    ),
    "button_text": "Отримати безкоштовну оцінку →",
    "button_href": "#cta-form",
    "show_telegram": True,
}


def strip_for_category(category: str | None) -> dict[str, Any]:
    """Urgent banner for the emergency (rescue) landing, a calm strip for the rest."""
    return dict(URGENT_STRIP if category == "rescue" else BRAND_STRIP)
