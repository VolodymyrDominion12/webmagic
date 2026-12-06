# SPEC-001: Доменна модель та схема PostgreSQL

- **Статус:** `IMPLEMENTED`
- **Фаза Roadmap:** Phase 1
- **Залежності:** —
- **Останнє оновлення:** 2026-12-06

---

## 1. Мета та контекст

Визначити реляційну + `JSONB` модель даних у PostgreSQL 16 для платформи `webmagic.tech`, яка дозволяє:
- зберігати необмежену кількість SEO-лендінгів під різні болі бізнесу (з підтримкою локалей `uk`, `en`);
- збирати сторінки з впорядкованих модульних блоків та перевикористовуваних компонентів;
- керувати 301-редиректами при зміні URL;
- збирати ліди з повною атрибуцією (сторінка, UTM-мітки, результати автодіагностики URL).

## 2. Не-цілі (Out of Scope)

- Мультитенантність (окремі кабінети для зовнішніх клієнтів) — не потрібна в MVP.
- Повноцінне версіонування історії кожного редагування (додається за потреби пізніше).

---

## 3. Сутності та схема таблиць

### 3.1. `pages` — Сторінки та лендінги

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Унікальний ідентифікатор (UUIDv7/UUIDv4) |
| `slug` | `VARCHAR(160)` | `NOT NULL` | URL-шлях без початкового `/`, напр. `likuvannya-sajtiv-vid-virusiv`; для головної — `""` (порожній рядок) |
| `locale` | `VARCHAR(5)` | `NOT NULL DEFAULT 'uk'` | Код мови (`uk`, `en`) |
| `page_type` | `VARCHAR(32)` | `NOT NULL DEFAULT 'landing'` | `home`, `landing`, `service_hub`, `legal` |
| `category` | `VARCHAR(64)` | `NULL` | Група послуги (`rescue`, `audit`, `migration`, `dev`, `ai`, `support`) |
| `status` | `VARCHAR(16)` | `NOT NULL DEFAULT 'draft'` | `draft`, `published`, `archived` |
| `internal_title` | `VARCHAR(200)` | `NOT NULL` | Назва в адмінці |
| `h1` | `VARCHAR(200)` | `NOT NULL` | Єдиний `<h1>` на сторінці |
| `seo_title` | `VARCHAR(120)` | `NOT NULL` | Тег `<title>` (рекомендовано 50–65 символів) |
| `seo_description` | `VARCHAR(320)` | `NOT NULL` | `<meta name="description">` (рекомендовано 130–160 символів) |
| `seo_robots` | `VARCHAR(64)` | `NOT NULL DEFAULT 'index,follow'` | Директива індексації |
| `canonical_url` | `VARCHAR(300)` | `NULL` | Явний canonical (якщо `NULL` — генерується автоматично) |
| `og_image_url` | `VARCHAR(300)` | `NULL` | Зображення для OpenGraph (1200×630) |
| `schema_service_json` | `JSONB` | `NULL` | Додаткові параметри для Schema.org `Service` (ціновий діапазон, тип послуги) |
| `sitemap_priority` | `NUMERIC(2,1)` | `NOT NULL DEFAULT 0.8` | Пріоритет для `sitemap.xml` (`0.1`..`1.0`) |
| `translation_group_id` | `UUID` | `NULL` | Спільний ID для зв'язки `hreflang` між мовами |
| `published_at` | `TIMESTAMPTZ` | `NULL` | Дата першої публікації |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Дата створення |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Дата останнього оновлення (використовується в `lastmod` sitemap) |

**Індекси та обмеження:**
- `UNIQUE (locale, slug)`
- `INDEX idx_pages_status_locale ON pages (status, locale)`
- `CHECK (slug ~ '^[a-z0-9-]*$')` — тільки латиниця в нижньому регістрі, цифри та дефіс.

---

### 3.2. `page_blocks` — Блоки конструктора на сторінці

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Ідентифікатор блоку |
| `page_id` | `UUID` | `FK -> pages.id ON DELETE CASCADE` | Батьківська сторінка |
| `block_type` | `VARCHAR(48)` | `NOT NULL` | Тип блоку з реєстру `SPEC-002` |
| `reusable_component_id` | `UUID` | `FK -> reusable_components.id ON DELETE SET NULL, NULL` | Якщо заповнено — контент береться з перевикористовуваного компонента |
| `anchor_id` | `VARCHAR(64)` | `NULL` | HTML `id` для якірних посилань (`#pricing`, `#faq`) |
| `sort_order` | `INTEGER` | `NOT NULL DEFAULT 0` | Порядок рендерингу на сторінці |
| `is_visible` | `BOOLEAN` | `NOT NULL DEFAULT true` | Можливість тимчасово приховати блок без видалення |
| `content_json` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Структурований контент блоку (валідується Pydantic) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

**Індекси:**
- `INDEX idx_page_blocks_page_order ON page_blocks (page_id, sort_order)`

---

### 3.3. `reusable_components` — Спільні перевикористовувані блоки

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `key` | `VARCHAR(80)` | `UNIQUE NOT NULL` | Наприклад `about_author_uk`, `guarantees_uk` |
| `title` | `VARCHAR(160)` | `NOT NULL` | Назва в адмінці |
| `block_type` | `VARCHAR(48)` | `NOT NULL` | Тип блоку з `SPEC-002` |
| `content_json` | `JSONB` | `NOT NULL` | Контент блоку |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

> **Інваріант:** При оновленні `reusable_components` кеш Redis інвалідується для всіх сторінок, які на нього посилаються.

---

### 3.4. `leads` — Заявки клієнтів

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `source_page_id` | `UUID` | `FK -> pages.id ON DELETE SET NULL, NULL` | З якого лендінгу прийшов лід |
| `source_slug` | `VARCHAR(160)` | `NULL` | Збережений slug на момент заявки |
| `client_name` | `VARCHAR(120)` | `NOT NULL` | Ім'я клієнта |
| `contact` | `VARCHAR(160)` | `NOT NULL` | Телефон, `@telegram` або email |
| `contact_channel` | `VARCHAR(24)` | `NOT NULL DEFAULT 'telegram'` | `telegram`, `viber`, `phone`, `email` |
| `site_url` | `VARCHAR(300)` | `NULL` | Сайт клієнта (якщо вказав) |
| `problem_description` | `TEXT` | `NULL` | Опис проблеми |
| `selected_package` | `VARCHAR(120)` | `NULL` | Якщо клієнт натиснув конкретний тариф |
| `audit_run_id` | `UUID` | `FK -> audit_runs.id ON DELETE SET NULL, NULL` | Посилання на експрес-перевірку URL |
| `utm_json` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | `utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `referrer` |
| `status` | `VARCHAR(24)` | `NOT NULL DEFAULT 'new'` | `new`, `contacted`, `in_progress`, `won`, `lost`, `spam` |
| `telegram_notified_at` | `TIMESTAMPTZ` | `NULL` | Коли надіслано алерт у Telegram |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

---

### 3.5. `audit_runs` — Результати лід-магніту «Експрес-діагностика URL»

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `target_url` | `VARCHAR(500)` | `NOT NULL` | Нормалізований URL сайту |
| `http_status` | `INTEGER` | `NULL` | Фінальний HTTP-код |
| `ttfb_ms` | `INTEGER` | `NULL` | Час першого байту (мс) |
| `health_score` | `INTEGER` | `NULL` | Зведений бал `0..100` |
| `checks_json` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Деталі перевірок (SSL, заголовки, SEO-теги, редиректи) |
| `client_ip_hash` | `VARCHAR(64)` | `NOT NULL` | SHA-256 хеш IP (для антиаб'юзу без зберігання сирого IP) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

---

### 3.6. `redirects` — 301-редиректи (захист SEO)

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `from_path` | `VARCHAR(300)` | `UNIQUE NOT NULL` | Старий шлях, напр. `/virus-fix` |
| `to_path` | `VARCHAR(300)` | `NOT NULL` | Новий шлях, напр. `/likuvannya-sajtiv-vid-virusiv` |
| `status_code` | `INTEGER` | `NOT NULL DEFAULT 301` | `301` або `308` |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT true` | |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

---

### 3.7. `admin_users` — Доступ до адмін-панелі

| Поле | Тип PostgreSQL | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `email` | `VARCHAR(160)` | `UNIQUE NOT NULL` | Логін адміністратора |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | Хеш `Argon2id` |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT true` | |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

---

## 4. Критерії приймання (Acceptance Criteria)

- [ ] **AC-1:** Alembic міграції чисто накочуються (`upgrade head`) і відкочуються (`downgrade base`) на чистій PostgreSQL 16.
- [ ] **AC-2:** Спроба зберегти сторінку зі `slug`, що містить пробіли, великі літери або кирилицю, відхиляється на рівні Pydantic та DB `CHECK constraint`.
- [ ] **AC-3:** Видалення `Page` каскадно видаляє її `page_blocks`, але зберігає пов'язані `leads` (із `source_page_id = NULL` та збереженим `source_slug`).
- [ ] **AC-4:** Два лендінги можуть мати однаковий `slug` лише в різних локалях (`uk` та `en`), але не в одній локалі.
