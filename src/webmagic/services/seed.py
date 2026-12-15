"""Idempotent seed script for initial WebMagic pages, reusable components, and redirects."""

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from webmagic.core.config import settings
from webmagic.core.database import async_session_factory
from webmagic.core.redis import page_cache
from webmagic.core.security import hash_password
from webmagic.domain.blocks import validate_block_content
from webmagic.domain.models import AdminUser, Page, PageBlock, Redirect, ReusableComponent
from webmagic.services.seed_landings import get_additional_landings_seed_data


async def seed_database(session: AsyncSession) -> None:
    now = datetime.now(UTC)

    # 0. Bootstrap initial admin user if missing
    admin_email = settings.admin_email.strip().lower()
    admin_stmt = select(AdminUser).where(AdminUser.email == admin_email)
    if (await session.execute(admin_stmt)).scalar_one_or_none() is None:
        session.add(
            AdminUser(
                email=admin_email,
                password_hash=hash_password(settings.admin_password.get_secret_value()),
                is_active=True,
            )
        )
        await session.flush()

    # 1. Reusable component: About author
    author_stmt = select(ReusableComponent).where(ReusableComponent.key == "about_author_uk")
    author_component = (await session.execute(author_stmt)).scalar_one_or_none()
    author_content = {
        "title": "Хто працюватиме з вашим сайтом",
        "name": "Володимир, засновник WebMagic",
        "experience_badge": "15+ років у створенні веб-систем на Python",
        "bio": (
            "Працюю напряму з власниками бізнесу без посередників і зайвих витрат. "
            "Поєдную 15+ років системної інженерії із сучасними інструментами ШІ, "
            "щоб вирішувати технічні проблеми сайтів швидко, прозоро й без болючих перебудов."
        ),
        "photo_url": None,
        "highlights": [
            "15+ років досвіду в архітектурі веб-систем",
            "Повний бекап до початку будь-яких змін",
            "Прямий зв'язок у Telegram та зрозуміла гарантія",
        ],
    }
    validate_block_content("about_author", author_content)

    if author_component is None:
        author_component = ReusableComponent(
            key="about_author_uk",
            title="Про засновника WebMagic (UK)",
            block_type="about_author",
            content_json=author_content,
        )
        session.add(author_component)
        await session.flush()

    # 2. Home Hub Page (slug="")
    home_stmt = select(Page).where(Page.locale == "uk", Page.slug == "")
    home_page = (await session.execute(home_stmt)).scalar_one_or_none()
    if home_page is None:
        home_page = Page(
            slug="",
            locale="uk",
            page_type="home",
            category=None,
            status="published",
            internal_title="Головна — WebMagic",
            h1="Спокійні рішення для вашого сайту — досвід 15+ років, підсилений ШІ",
            seo_title="WebMagic — Лікування, аудит, доробка та розробка сайтів з ШІ",
            seo_description=(
                "Допомагаємо малому та середньому бізнесу безболісно вирішувати проблеми сайтів: "
                "лікування вірусів, технічний аудит, доробка, перенесення та швидка розробка."
            ),
            sitemap_priority=Decimal("1.0"),
            published_at=now,
        )
        session.add(home_page)
        await session.flush()

        home_blocks: list[tuple[str, str, dict[str, Any], uuid.UUID | None]] = [
            (
                "hero",
                "top",
                {
                    "badge": "WebMagic · 15+ років веб-інженерії + ШІ",
                    "headline": "Спокійні рішення для вашого сайту без болючих перебудов",
                    "subheadline": (
                        "Штучний інтелект у руках досвідченого інженера знімає рутину й прискорює "
                        "роботу в рази. Замість «знести все і будувати заново» ми точно лікуємо, "
                        "прискорюємо та автоматизуємо ваш бізнес-сайт."
                    ),
                    "primary_cta_text": "Обрати вашу задачу",
                    "primary_cta_href": "#services",
                    "secondary_cta_text": "Написати в Telegram",
                    "secondary_cta_href": settings.contact_telegram_url,
                    "trust_bullets": [
                        "Діагностика та план дій за 24 години",
                        "Резервна копія перед кожною зміною",
                        "Прозорі пакети без нав'язаних робіт",
                    ],
                    "theme": "dark",
                    "price_hint": "від 2 500 грн · фіксована ціна до старту",
                    # TODO: replace mock proof_items & stats with verified metrics
                    "proof_badge": "Приклад діагностики (мок)",
                    "proof_title": "Результат точкової роботи за 1 день",
                    "proof_items": [
                        {
                            "label": "Швидкість (LCP)",
                            "before": "4.8 с",
                            "after": "1.2 с",
                            "status": "ok",
                        },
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
                        {"value": "до 24 год", "label": "діагностика і старт"},
                        {"value": "30 днів", "label": "гарантія на роботи"},
                    ],
                },
                None,
            ),
            (
                "ai_solution",
                "approach",
                {
                    "title": "Чому з WebMagic простіше та спокійніше",
                    "lead_text": (
                        "ШІ не замінює інженера — він дозволяє миттєво знайти першопричину "
                        "і зробити якісну роботу доступною для малого та середнього бізнесу."
                    ),
                    "pillars": [
                        {
                            "title": "Точкові рішення замість дорогих перебудов",
                            "description": (
                                "Зберігаємо робочий фундамент і позиції в Google, усуваючи лише "
                                "те, що реально заважає продажам."
                            ),
                        },
                        {
                            "title": "Швидкість ШІ + контроль Senior-розробника",
                            "description": (
                                "Кожну правку перевіряє інженер із 15+ роками досвіду — "
                                "жодних «магічних» зламаних релізів."
                            ),
                        },
                        {
                            "title": "Зрозуміла мова і чесний кошторис",
                            "description": (
                                "Пояснюємо без складного жаргону та фіксуємо вартість "
                                "до початку робіт."
                            ),
                        },
                    ],
                    "reassurance_note": (
                        "Навіть якщо старий підрядник зник або сайт «ліг» у розпал продажів — "
                        "вихід є, і він простіший, ніж здається."
                    ),
                },
                None,
            ),
            ("about_author", "about", {}, author_component.id),
            (
                "cta_form",
                "cta-form",
                {
                    "title": "Розкажіть про вашу ситуацію — запропоную найлегший шлях",
                    "subtitle": "Відповідаю особисто у робочий час протягом 1–2 годин.",
                    "submit_text": "Отримати спокійний план дій",
                    "show_site_url_field": True,
                    "telegram_url": settings.contact_telegram_url,
                },
                None,
            ),
        ]

        for idx, (b_type, anchor, content, comp_id) in enumerate(home_blocks):
            if comp_id is None:
                validate_block_content(b_type, content)
            session.add(
                PageBlock(
                    page_id=home_page.id,
                    block_type=b_type,
                    reusable_component_id=comp_id,
                    anchor_id=anchor,
                    sort_order=idx,
                    is_visible=True,
                    content_json=content,
                )
            )

    # 3. Flagship Landing #1: Malware Removal
    virus_slug = "likuvannya-sajtiv-vid-virusiv"
    virus_stmt = select(Page).where(Page.locale == "uk", Page.slug == virus_slug)
    virus_page = (await session.execute(virus_stmt)).scalar_one_or_none()
    if virus_page is None:
        virus_page = Page(
            slug=virus_slug,
            locale="uk",
            page_type="landing",
            category="rescue",
            status="published",
            internal_title="Лендінг: Лікування сайтів від вірусів",
            h1="Лікування сайтів від вірусів та наслідків зламу за 24 години",
            seo_title="Лікування сайтів від вірусів в Україні — гарантія | WebMagic",
            seo_description=(
                "Швидке та безпечне очищення сайту від вірусів, шелів і редиректів на WordPress, "
                "OpenCart, PHP/Python. Зняття червоного екрана Google, захист та гарантія 30 днів."
            ),
            schema_service_json={
                "serviceType": "Website Malware Removal",
                "offers": {
                    "@type": "AggregateOffer",
                    "priceCurrency": "UAH",
                    "lowPrice": "2500",
                    "highPrice": "5500",
                },
            },
            sitemap_priority=Decimal("0.9"),
            published_at=now,
        )
        session.add(virus_page)
        await session.flush()

        virus_blocks: list[tuple[str, str, dict[str, Any], uuid.UUID | None]] = [
            (
                "hero",
                "top",
                {
                    "badge": "Екстрена допомога без втрати даних",
                    "headline": "Лікування сайтів від вірусів та наслідків зламу за 24 години",
                    "subheadline": (
                        "Знайдемо й видалимо приховані шели, редиректи та спам-сторінки, "
                        "закриємо вразливість і повернемо сайт у видачу Google — "
                        "без переробки дизайну та стресу."
                    ),
                    "primary_cta_text": "Перевірити сайт безкоштовно",
                    "primary_cta_href": "#url-checker",
                    "secondary_cta_text": "Терміново в Telegram",
                    "secondary_cta_href": settings.contact_telegram_url,
                    "trust_bullets": [
                        "Повний бекап файлів і БД до старту",
                        "Знімаємо санкції Google Safe Browsing",
                        "Гарантія 30 днів від повторного зараження",
                    ],
                },
                None,
            ),
            (
                "pain_points",
                "symptoms",
                {
                    "title": "Впізнаєте одну з цих проблем?",
                    "subtitle": (
                        "Не поспішайте видаляти сайт або замовляти новий — у 90% випадків "
                        "ситуація лікується чисто за 1 день."
                    ),
                    "items": [
                        {
                            "icon": "shield-alert",
                            "title": "Перенаправлення на казино або чужі сайти",
                            "description": (
                                "Клієнти з мобільних потрапляють на сторонні ресурси, "
                                "а Google Ads зупиняє рекламні кампанії."
                            ),
                        },
                        {
                            "icon": "alert-triangle",
                            "title": "Червоний екран браузера або блокування хостингом",
                            "description": (
                                "Chrome попереджає про небезпечний сайт, або хостер призупинив "
                                "роботу через розсилку спаму."
                            ),
                        },
                        {
                            "icon": "file-warning",
                            "title": "Ієрогліфи та тисячі чужих сторінок у Google",
                            "description": (
                                "У пошуку з'явилися невідомі товари чи тексти (Japanese SEO spam), "
                                "які збивають ваші реальні позиції."
                            ),
                        },
                    ],
                },
                None,
            ),
            (
                "ai_solution",
                "solution",
                {
                    "title": "Як ШІ + 15+ років досвіду лікують сайт безболісно",
                    "lead_text": (
                        "Автоматичні антивіруси часто пропускають обфусковані бекдори. "
                        "Ми поєднуємо ШІ-аналіз аномалій у коді з ручною інженерною перевіркою."
                    ),
                    "pillars": [
                        {
                            "title": "Глибока деобфускація коду з ШІ",
                            "description": (
                                "Швидко знаходимо замасковані PHP/JS шели у файлах, cron-задачах "
                                "та таблицях бази даних."
                            ),
                        },
                        {
                            "title": "Закриваємо діру, а не лише симптоми",
                            "description": (
                                "Оновлюємо вразливі плагіни, змінюємо ключі доступу, обмежуємо "
                                "права файлів і налаштовуємо захисні заголовки."
                            ),
                        },
                        {
                            "title": "Чистий звіт і розблокування в Google",
                            "description": (
                                "Подаємо запит на перегляд у Google Search Console і передаємо "
                                "зрозумілий список усіх виконаних дій."
                            ),
                        },
                    ],
                    "reassurance_note": (
                        "Ваші замовлення, товари, база клієнтів і SEO-структура залишаються "
                        "недоторканими завдяки попередній резервній копії."
                    ),
                },
                None,
            ),
            (
                "url_checker",
                "url-checker",
                {
                    "title": "Експрес-перевірка здоров'я вашого сайту",
                    "subtitle": (
                        "Перевіримо HTTPS, швидкість відповіді, захисні заголовки та базові "
                        "SEO-сигнали за кілька секунд."
                    ),
                    "placeholder": "https://vash-site.com.ua",
                    "button_text": "Перевірити сайт",
                    "privacy_note": (
                        "Перевірка безпечна, не змінює жодних файлів і не навантажує сервер."
                    ),
                },
                None,
            ),
            (
                "process_steps",
                "process",
                {
                    "title": "4 спокійні кроки до чистого сайту",
                    "steps": [
                        {
                            "step_number": 1,
                            "title": "Безкоштовна оцінка та фіксація ціни",
                            "description": (
                                "Оглядаємо симптоми, підтверджуємо обсяг робіт і погоджуємо "
                                "фіксовану вартість до старту."
                            ),
                        },
                        {
                            "step_number": 2,
                            "title": "Ізольований бекап",
                            "description": (
                                "Створюємо повну резервну копію файлів і бази даних, щоб ви були "
                                "на 100% захищені від втрати інформації."
                            ),
                        },
                        {
                            "step_number": 3,
                            "title": "Очищення та закриття вразливостей",
                            "description": (
                                "Видаляємо вірусний код, бекдори, фейкових адмінів та закриваємо "
                                "точку проникнення."
                            ),
                        },
                        {
                            "step_number": 4,
                            "title": "Перевірка, звіт і гарантія 30 днів",
                            "description": (
                                "Тестуємо форми й замовлення, подаємо на розблокування в Google "
                                "та надаємо місячну гарантію."
                            ),
                        },
                    ],
                },
                None,
            ),
            (
                "pricing",
                "pricing",
                {
                    "title": "Прозорі пакети лікування",
                    "subtitle": "Точну суму називаємо одразу після діагностики — без сюрпризів.",
                    "currency": "грн",
                    "tiers": [
                        {
                            "name": "Базове очищення",
                            "price_label": "від 2 500 грн",
                            "duration": "4–12 годин",
                            "is_highlighted": False,
                            "features": [
                                "Повний бекап перед стартом",
                                "Видалення вірусів та редиректів",
                                "Оновлення ключових паролів і прав",
                                "Короткий звіт про виправлення",
                            ],
                            "cta_text": "Обрати Базовий",
                        },
                        {
                            "name": "Комплексний захист",
                            "price_label": "від 4 000 грн",
                            "duration": "до 24 годин",
                            "is_highlighted": True,
                            "features": [
                                "Усе з пакету «Базове очищення»",
                                "Глибокий пошук бекдорів у БД та cron",
                                "Зняття з чорних списків Google / хостера",
                                "Базове налаштування Cloudflare / WAF",
                                "Гарантія 30 днів від повторного зламу",
                            ],
                            "cta_text": "Обрати Комплексний",
                        },
                        {
                            "name": "Лікування + Опіка",
                            "price_label": "від 5 500 грн",
                            "duration": "1–2 дні + 1 міс підтримки",
                            "is_highlighted": False,
                            "features": [
                                "Усе з пакету «Комплексний захист»",
                                "Оптимізація швидкості завантаження",
                                "Налаштування щоденних зовнішніх бекапів",
                                "30 днів технічного моніторингу 24/7",
                            ],
                            "cta_text": "Обрати з опікою",
                        },
                    ],
                },
                None,
            ),
            (
                "cases",
                "cases",
                {
                    "title": "Приклади «Було → Стало»",
                    "items": [
                        {
                            "niche": "Інтернет-магазин на OpenCart",
                            "before": (
                                "Мобільний трафік перенаправлявся на сторонні сайти, "
                                "Google Ads зупинив рекламу."
                            ),
                            "after": (
                                "Виявили прихований інжект у модифікаторах OCMOD і БД, "
                                "оновили захист — реклама запрацювала наступного дня."
                            ),
                            "metric_badge": "Відновлено за 9 годин",
                        },
                        {
                            "niche": "Сайт медичної клініки на WordPress",
                            "before": (
                                "У видачі Google з'явилося 1 400 спам-сторінок, "
                                "хостинг обмежив роботу через навантаження."
                            ),
                            "after": (
                                "Очистили 11 шелів, закрили діру в старому плагіні, "
                                "прибрали спам із індексу без втрати основних позицій."
                            ),
                            "metric_badge": "0 втрачених позицій",
                        },
                    ],
                },
                None,
            ),
            ("about_author", "about", {}, author_component.id),
            (
                "faq",
                "faq",
                {
                    "title": "Часті питання",
                    "items": [
                        {
                            "question": "Чи не зникнуть товари, замовлення або позиції в Google?",
                            "answer": (
                                "Ні. Перед будь-якими діями робимо повну резервну копію, "
                                "а всі ваші URL та контент залишаються на місці."
                            ),
                        },
                        {
                            "question": "Як працює гарантія 30 днів?",
                            "answer": (
                                "Якщо протягом 30 днів вірус повернеться через ту саму диру, "
                                "ми повторно очистимо й захистимо сайт безкоштовно."
                            ),
                        },
                        {
                            "question": "Які доступи потрібні для початку діагностики?",
                            "answer": (
                                "Достатньо доступу до хостингу або SSH/FTP та адмінки сайту. "
                                "Після завершення робіт усі тимчасові паролі оновлюються."
                            ),
                        },
                    ],
                },
                None,
            ),
            (
                "cta_form",
                "cta-form",
                {
                    "title": "Поверніть спокій і роботу сайту вже сьогодні",
                    "subtitle": (
                        "Надішліть адресу сайту — швидко подивлюся симптоми і скажу "
                        "точну вартість та термін вирішення."
                    ),
                    "submit_text": "Замовити безкоштовну оцінку",
                    "show_site_url_field": True,
                    "telegram_url": settings.contact_telegram_url,
                },
                None,
            ),
        ]

        for idx, (b_type, anchor, content, comp_id) in enumerate(virus_blocks):
            if comp_id is None:
                validate_block_content(b_type, content)
            session.add(
                PageBlock(
                    page_id=virus_page.id,
                    block_type=b_type,
                    reusable_component_id=comp_id,
                    anchor_id=anchor,
                    sort_order=idx,
                    is_visible=True,
                    content_json=content,
                )
            )

    # 4. Seed remaining core commercial landings (audit, dorobka, perenesennya, stvorennya)
    for spec in get_additional_landings_seed_data():
        slug = str(spec["slug"])
        exists = (
            await session.execute(select(Page).where(Page.locale == "uk", Page.slug == slug))
        ).scalar_one_or_none()
        if exists is not None:
            continue

        landing = Page(
            slug=slug,
            locale="uk",
            page_type="landing",
            category=spec["category"],
            status="published",
            internal_title=spec["internal_title"],
            h1=spec["h1"],
            seo_title=spec["seo_title"],
            seo_description=spec["seo_description"],
            schema_service_json=spec["schema_service_json"],
            sitemap_priority=spec["sitemap_priority"],
            published_at=now,
        )
        session.add(landing)
        await session.flush()

        raw_blocks: list[tuple[str, str, dict[str, Any]]] = spec["blocks"]
        final_blocks: list[tuple[str, str, dict[str, Any], uuid.UUID | None]] = []
        inserted_author = False
        for b_type, anchor, content in raw_blocks:
            if b_type == "faq" and not inserted_author:
                final_blocks.append(("about_author", "about", {}, author_component.id))
                inserted_author = True
            final_blocks.append((b_type, anchor, content, None))

        for idx, (b_type, anchor, content, comp_id) in enumerate(final_blocks):
            if comp_id is None:
                validate_block_content(b_type, content)
            session.add(
                PageBlock(
                    page_id=landing.id,
                    block_type=b_type,
                    reusable_component_id=comp_id,
                    anchor_id=anchor,
                    sort_order=idx,
                    is_visible=True,
                    content_json=content,
                )
            )

    # 5. Sample 301 redirects
    for from_path, to_path in (
        ("/virus-fix", f"/{virus_slug}"),
        ("/tilda-migration", "/perenesennya-sajtu"),
    ):
        redir_stmt = select(Redirect).where(Redirect.from_path == from_path)
        if (await session.execute(redir_stmt)).scalar_one_or_none() is None:
            session.add(
                Redirect(
                    from_path=from_path,
                    to_path=to_path,
                    status_code=301,
                    is_active=True,
                )
            )

    await session.commit()


async def main() -> None:
    await page_cache.connect()
    try:
        async with async_session_factory() as session:
            await seed_database(session)
        await page_cache.invalidate_all_pages()
    finally:
        await page_cache.close()
    print("Seed completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
