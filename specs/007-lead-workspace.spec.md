# SPEC-007: Робоче місце для обробки лідів (нотатки, історія, пошук, експорт)

- **Статус:** `IMPLEMENTED`
- **Фаза Roadmap:** Phase 6
- **Залежності:** `SPEC-001`, `SPEC-004`
- **Останнє оновлення:** 2026-12-16

---

## 1. Мета та контекст

Після запуску трафіку власник отримує заявки в Telegram і бачить їх у `/admin/leads`. Список
показував лише базові поля й дозволяв змінити статус, тому контекст заявки (UTM, експрес-аудит,
обраний пакет) губився, а історія роботи з клієнтом ніде не зберігалася.

SPEC-007 перетворює список на мінімальне робоче місце (CRM-lite):

1. Картка ліда `/admin/leads/{id}` з усім контекстом заявки та результатом експрес-аудиту.
2. Нотатки менеджера й автоматична історія змін статусу.
3. Пошук, фільтр за статусом і пагінація списку.
4. Експорт відфільтрованих лідів у CSV (резервна копія / облік).
5. Лічильники «В роботі» та «Успішні угоди» на дашборді.

## 2. Не-цілі (Out of Scope)

- Багатокористувацькі ролі, права доступу й призначення відповідального менеджера.
- Нагадування, email-розсилки, синхронізація із зовнішніми CRM.
- Редагування контактних даних клієнта з адмінки (джерело істини — заявка).
- Файлові вкладення та двостороннє листування з клієнтом.

---

## 3. Модель даних

Нова таблиця `lead_activities` (міграція `0004_lead_activities`):

| Поле | Тип | Примітки |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `lead_id` | `UUID` | FK `leads.id`, `ON DELETE CASCADE`, NOT NULL |
| `kind` | `String(24)` | `note` або `status_change` (CHECK constraint) |
| `body` | `TEXT` | Текст нотатки (для `note`), інакше `NULL` |
| `old_status` | `String(24)` | Попередній статус (для `status_change`) |
| `new_status` | `String(24)` | Новий статус (для `status_change`) |
| `author_email` | `String(160)` | Email адміністратора із сесії |
| `created_at` | `TIMESTAMPTZ` | `server_default=now()` |

Індекс: `(lead_id, created_at)` для швидкої побудови історії.

Подія «лід створено» не дублюється в таблиці — вона показується з `leads.created_at`. Це
зберігає зворотну сумісність із уже наявними записами без backfill-логіки.

---

## 4. Контракти та бізнес-правила

### 4.1. Список лідів `GET /admin/leads`

- Query-параметри: `status` (один із `new | contacted | in_progress | won | lost | spam`) та
  `q` (пошуковий рядок, до 120 символів).
- Пошук регістронезалежний (ILIKE) за полями `client_name`, `contact`, `site_url`,
  `source_slug`, `problem_description`, `selected_package`.
- Рядок пошуку розбивається на токени (до 5); кожен токен має знайтися хоча б в одному полі
  (AND між токенами, OR між полями). Wildcards `%` і `_` екрануються.
- Фільтр за статусом і пошук комбінуються; невідомий статус ігнорується (як і раніше).
- Сортування: `created_at DESC, id DESC`. Пагінація: 25 записів на сторінку, `page` ≥ 1.
- Сторінка повертає `LeadPage(items, total, page, page_size, pages)`; посилання пагінації
  зберігають `status` і `q`.

### 4.2. Картка ліда `GET /admin/leads/{lead_id}`

- Невідомий UUID → `404`.
- Показує: контакт, канал, сайт, джерело (`source_slug`, посилання на редактор сторінки за
  `source_page_id`), пакет, опис болю, UTM/`entry_cta`, час створення, факт та час
  Telegram-сповіщення.
- Блок експрес-аудиту (якщо `lead.audit_run` існує): health score, target/final URL, HTTP-статус,
  TTFB, SSL, відсутні security-заголовки, positives, recommendations.
- Хронологія: подія створення + усі `lead_activities` (новіші зверху) із автором і часом.
- Форми: зміна статусу й додавання нотатки (обидві з CSRF).

### 4.3. Зміна статусу `POST /admin/leads/{lead_id}/status`

- Статус має належати `VALID_LEAD_STATUSES`.
- Якщо статус фактично змінився — створюється `LeadActivity(kind="status_change",
  old_status=<старий>, new_status=<новий>, author_email=<сесія>)`. Повторний вибір того самого
  статусу не створює запису.
- Форма підтримує необов'язкове поле `redirect_to` — локальний шлях, куди повернутися після
  збереження (за замовчуванням `/admin/leads`). Абсолютні та protocol-relative URL
  відхиляються (захист від open redirect).
- HTMX/JSON-запити, як і раніше, отримують `{"id": ..., "status": ...}`.

### 4.4. Нотатка `POST /admin/leads/{lead_id}/notes`

- Поле `body` після `strip()` має довжину 1–2000 символів, інакше `422`.
- Створює `LeadActivity(kind="note", body=..., author_email=<сесія>)`.
- Успіх → `303` на `/admin/leads/{lead_id}`. Без валідного CSRF → `403`.

### 4.5. Експорт `GET /admin/leads/export.csv`

- Ті самі фільтри `status` і `q`, що й у списку; пагінація не застосовується.
- Формат: UTF-8 із BOM, CSV за RFC 4180 (коми, CRLF), заголовок + один рядок на ліда.
- Колонки: `created_at, status, client_name, contact, contact_channel, site_url, source_slug,
  selected_package, problem_description, entry_cta, utm_json, audit_health_score,
  telegram_notified_at`.
- Захист від CSV-formula injection: значення, що починаються з `=`, `+`, `-`, `@`, табуляції
  або CR, отримують префікс `'`.
- Відповідь: `text/csv; charset=utf-8`,
  `Content-Disposition: attachment; filename="webmagic-leads-YYYYMMDD-HHMM.csv"`,
  `Cache-Control: no-store`.

### 4.6. Дашборд

- `DashboardStats` додає `in_progress_leads` (`contacted` + `in_progress`) і `won_leads` (`won`);
  вони рахуються одним груповим запитом разом із `new_leads`.

---

## 5. Вимоги до безпеки та продуктивності

- Усі нові маршрути (`/admin/leads*`) захищені `require_admin`; усі мутації — CSRF-перевіркою.
- Пошук параметризований через ORM; wildcards екрануються, довжина `q` обмежена.
- CSV не містить сирих IP (їх немає в моделі) і захищений від ін'єкції формул.
- Експорт використовує `selectinload(Lead.audit_run)`, щоб уникнути N+1; історія ліда має індекс.
- `redirect_to` допускає лише шлях, що починається з одного `/` і не з `//`.

---

## 6. Критерії приймання (Acceptance Criteria)

- [x] **AC-1:** Нотатка, збережена через `POST /admin/leads/{id}/notes` із CSRF, створює
  `LeadActivity(kind="note")` з email адміністратора й видима в картці ліда; без CSRF → `403`,
  порожня/задовга нотатка → `422`.
- [x] **AC-2:** Зміна статусу створює `LeadActivity(kind="status_change")` зі `old_status` і
  `new_status`; повторна зміна на той самий статус активності не створює.
- [x] **AC-3:** `GET /admin/leads?q=<токен>` знаходить ліда за іменем/контактом/сайтом/slug/описом
  і не повертає нерелевантних; фільтр `status` комбінується з пошуком.
- [x] **AC-4:** `GET /admin/leads/export.csv` з активним фільтром повертає CSV із BOM, заголовком
  і лише відфільтрованими лідами; клітинки з формулами екрановані префіксом `'`; без сесії →
  `303` на `/admin/login`.
- [x] **AC-5:** `GET /admin/leads/{id}` показує контекст заявки, аудит (score/TTFB/заголовки),
  UTM і хронологію; невідомий UUID → `404`; список пагінується по 25 записів.
- [x] **AC-6:** Дашборд показує лічильники `in_progress_leads` і `won_leads`, які відповідають
  фактичним статусам ліда.

Автотести: `tests/test_lead_export.py` (unit: CSV, формули, BOM) і
`tests/test_lead_workspace.py` (інтеграція PostgreSQL + Redis, пропускається без
`TEST_DATABASE_URL`).
