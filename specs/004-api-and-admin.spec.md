# SPEC-004: Маршрути, Адмін-конструктор, Ліди та AI-чернетки

- **Статус:** `IMPLEMENTED`
- **Фаза Roadmap:** Phase 2–4
- **Залежності:** `SPEC-001`, `SPEC-002`, `SPEC-003`
- **Останнє оновлення:** 2026-12-06

---

## 1. Мета та контекст

Описати всі зовнішні та внутрішні інтерфейси WebMagic:
1. Публічні SSR-маршрути.
2. Адмін-конструктор лендінгів (HTMX).
3. Публічний та внутрішній REST API (`/api/v1`).
4. Прийом заявок + Telegram-сповіщення.
5. Генерація чернеток лендінгів за допомогою ШІ.

---

## 2. Публічні маршрути (SSR)

| Метод | Шлях | Опис |
| :--- | :--- | :--- |
| `GET` | `/` | Головна сторінка-хаб WebMagic (`slug=""`, `locale="uk"`) |
| `GET` | `/{slug}` | Публічний SEO-лендінг або 301-редирект або 404 |
| `GET` | `/sitemap.xml` | Динамічна карта сайту |
| `GET` | `/robots.txt` | Правила для пошукових роботів |
| `GET` | `/health` | Healthcheck для Docker / моніторингу (перевіряє PG + Redis) |

---

## 3. Публічний API (`/api/v1`)

### 3.1. `POST /api/v1/leads` — Створення заявки
- Підтримує як `application/json`, так і `application/x-www-form-urlencoded` (для HTMX-форм, де при `HX-Request: true` повертає дружній HTML-фрагмент подяки).
- **Вхідні поля:** `client_name`, `contact`, `contact_channel`, `site_url` (optional), `problem_description` (optional), `selected_package` (optional), `source_slug`, `audit_run_id` (optional), `utm_json`, приховане honeypot-поле `website_hp` (має бути порожнім).
- **Антиспам:**
  - Якщо `website_hp` заповнене — повертаємо фіктивний `200 OK` (тихо ігноруємо спам-бота, не шлемо в Telegram).
  - Rate limit: не більше 5 заявок з однієї IP-адреси за 10 хвилин.
- **Побічний ефект:** фонове відправлення форматованого повідомлення власнику в Telegram Bot API з повторною спробою при тимчасовій помилці мережі.

### 3.2. `POST /api/v1/audit/quick` — Експрес-перевірка сайту (Phase 3)
- Приймає `{"url": "https://example.com"}`.
- Rate limit: 5 запитів / 15 хв на IP-хеш.
- Повертає `AuditResult` (JSON або HTMX HTML-картку): `audit_run_id`, `health_score`, `ssl_ok`, `ssl_days_left`, `ttfb_ms`, `security_headers`, `seo_basics`, `friendly_summary`.
- **Обов'язково:** SSRF-захист (деталізується в `SPEC-005` перед початком Phase 3).

### 3.3. `GET /api/v1/pages/{slug}` — Read-only JSON сторінки
- Повертає структурований JSON опублікованої сторінки + її блоків (страховка для майбутніх інтеграцій або окремого фронту згідно з ADR-001).

---

## 4. Адмін-конструктор (`/admin`)

Усі маршрути `/admin/*` (крім `/admin/login`) захищені сесійною автентифікацією + CSRF-перевіркою.

| Метод | Шлях | Опис |
| :--- | :--- | :--- |
| `GET/POST` | `/admin/login`, `POST /admin/logout` | Вхід / вихід адміністратора |
| `GET` | `/admin/` | Дашборд: кількість опублікованих лендінгів, нові ліди, швидка кнопка «Новий лендінг» |
| `GET/POST` | `/admin/pages` | Список сторінок, створення нової сторінки |
| `POST` | `/admin/pages/{id}/clone` | Клонування існуючого лендінгу разом з усіма блоками під нову біль |
| `GET/POST` | `/admin/pages/{id}` | Редагування SEO-метаданих, статусу (`draft`/`published`), SEO-чеклист |
| `POST` | `/admin/pages/{id}/blocks` | Додавання блоку обраного типу (HTMX) |
| `PUT/DELETE` | `/admin/pages/{id}/blocks/{block_id}` | Оновлення контенту/видимості або видалення блоку (HTMX) |
| `POST` | `/admin/pages/{id}/blocks/reorder` | Зміна порядку блоків (`sort_order`) |
| `GET` | `/admin/preview/{id}` | Живе прев'ю сторінки (навіть у статусі `draft`, із `noindex`) |
| `GET/POST` | `/admin/components` | Керування `reusable_components` |
| `GET/POST` | `/admin/redirects` | Керування 301-редиректами |
| `GET/PATCH` | `/admin/leads` | Перегляд заявок та зміна статусу |
| `POST` | `/admin/ai/generate-draft` | Генерація повної чернетки лендінгу за описом болю (Phase 4) |

---

## 5. Контракт AI-генератора чернеток (Phase 4)

- **Вхід:**
  - `business_pain` (опис болю клієнта)
  - `target_audience` (напр. *власники інтернет-магазинів на OpenCart / WordPress*)
  - `seo_keywords` (список ключових фраз)
  - `price_hint` (орієнтовна ціна, напр. *від 2 500 грн*)
  - `locale` (`uk` за замовчуванням)
- **Вихід:** новий `Page` зі статусом `draft` та 8–9 провалідованими блоками (`hero`, `pain_points`, `ai_solution`, `url_checker`, `process_steps`, `pricing`, `faq`, `cta_form`), готовими до ручної редактури.
- **Системне обмеження:** ШІ **ніколи** не публікує сторінку автоматично — статус завжди `draft`.

---

## 6. Критерії приймання (Acceptance Criteria)

- [ ] **AC-1:** Неавторизований запит на будь-який `/admin/*` (крім `/admin/login`) перенаправляє на `/admin/login` (`303`) або повертає `401` для HTMX/API.
- [ ] **AC-2:** Збереження або перевпорядкування блоків у `/admin/pages/{id}` миттєво інвалідує Redis-кеш відповідного публічного URL.
- [ ] **AC-3:** Відправка `POST /api/v1/leads` із валідними даними створює запис у БД і викликає `TelegramNotifier` (у тестах — мок).
- [ ] **AC-4:** Відправка `POST /api/v1/leads` із заповненим honeypot-полем не створює запис у БД і не викликає Telegram.
- [ ] **AC-5:** Клонування сторінки створює незалежну копію в статусі `draft` з унікальним `slug` (напр. `{old_slug}-copy`) та копією всіх її `page_blocks`.
