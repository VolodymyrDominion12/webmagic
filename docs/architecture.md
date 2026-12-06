# Архітектура платформи WebMagic (`webmagic.tech`)

## 1. Архітектурні принципи

1. **SEO-First SSR:** Публічні сторінки віддаються сервером як готовий, семантичний HTML із мінімальним CSS/JS. Пошуковий робот і користувач бачать повний контент на першому байті.
2. **Modular Monolith (Python-native):** Один чітко структурований FastAPI-додаток із розділенням на доменні модулі. Простий деплой, швидке тестування, нульовий розсинхрон схем між бекендом і шаблонами.
3. **Typed Block Engine:** Кожен блок конструктора має строгу Pydantic v2 схему, зберігається в PostgreSQL `JSONB` і рендериться відповідним Jinja2-паршалом.
4. **Spec-Driven Evolution:** Зміни в моделі даних, API чи SEO-контракті спершу фіксуються у `specs/`, а потім реалізуються.

---

## 2. Високорівнева схема системи

```mermaid
flowchart TB
    subgraph Edge["Вхідний шар (webmagic.tech)"]
        Caddy["Caddy 2 (Auto TLS / HTTP3 / Compression / Static)"]
    end

    subgraph App["FastAPI Modular Monolith"]
        Public["Public SSR Router (Pages, Sitemap, Robots, Redirects)"]
        Admin["Admin Constructor Router (HTMX + Alpine.js)"]
        API["JSON API v1 (Leads, URL Pre-Check, AI Drafts)"]
        SEO["SEO Engine (Meta, Canonical, JSON-LD, OpenGraph)"]
        Blocks["Block Registry & Pydantic Validators"]
        AIClient["AI Draft Service (LLM Provider Adapter)"]
        Checker["Async URL Health Checker (SSRF-safe)"]
        Notify["Telegram Notifier"]
    end

    subgraph Storage["Сховище та кеш"]
        PG[("PostgreSQL 16 (Pages, Blocks JSONB, Leads, Redirects)")]
        Redis[("Redis 7 (SSR HTML Cache, Rate Limits, Sessions)")]
        Media["Local / S3 Media (WebP Images)"]
    end

    Caddy --> Public
    Caddy --> Admin
    Caddy --> API
    Public --> Redis
    Public --> SEO
    Public --> Blocks
    Public --> PG
    Admin --> Blocks
    Admin --> AIClient
    Admin --> PG
    Admin --> Redis
    Admin --> Media
    API --> Checker
    API --> Notify
    API --> PG
```

---

## 3. Структура директорій проєкту

```text
webmagic/
├── docs/                        # Документація, дорожня карта, архітектура, ADR
│   ├── roadmap.md
│   ├── architecture.md
│   └── adr/
│       └── 001-frontend-ssr-stack.md
├── specs/                       # Spec-Driven Development специфікації (джерело істини)
│   ├── README.md
│   ├── SPEC_TEMPLATE.md
│   ├── 001-domain-model.spec.md
│   ├── 002-block-schema.spec.md
│   ├── 003-seo-engine.spec.md
│   └── 004-api-and-admin.spec.md
├── src/
│   └── webmagic/
│       ├── main.py              # FastAPI app factory & lifespan
│       ├── core/                # config, db, redis, security, logging
│       ├── domain/              # SQLAlchemy models & Pydantic block schemas
│       ├── services/            # seo, renderer, pages, leads, url_checker, ai_draft, telegram
│       ├── web/                 # SSR routers (public, admin) + Jinja2 filters
│       ├── api/                 # Versioned REST API (/api/v1)
│       ├── templates/           # Jinja2 layouts, blocks, admin UI
│       └── static/              # Compiled Tailwind CSS, minimal JS, icons, uploads
├── migrations/                  # Alembic migrations
├── tests/                       # unit, integration, seo contract tests
├── docker/                      # Caddyfile, helper scripts
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── Makefile
└── .env.example
```

---

## 4. Життєвий цикл публічного запиту (SSR + Cache)

1. Користувач або Googlebot запитує `GET https://webmagic.tech/likuvannya-sajtiv-vid-virusiv`.
2. **Caddy** термінує HTTPS (HTTP/2 + HTTP/3), стискає відповідь (`zstd`/`gzip`), віддає статику (`/static/*`) напряму з довгим `Cache-Control`.
3. **FastAPI Public Router**:
   - Перевіряє кеш HTML у Redis за ключем `ssr:page:{locale}:{slug}`.
   - Якщо **Cache HIT** — віддає готовий HTML за <15 мс (з `ETag` та коректними заголовками).
   - Якщо **Cache MISS**:
     - Шукає `Page(slug=..., status='published')` + `page_blocks` + `reusable_components` у PostgreSQL.
     - Якщо сторінку не знайдено — перевіряє таблицю `redirects` (віддає `301 Moved Permanently`) або кастомну сторінку `404` з навігацією по послугах.
     - Валідує блоки через `BlockRegistry`, генерує `SEOContext` (meta + JSON-LD), рендерить Jinja2, кешує в Redis (TTL 1 година) і повертає HTML.
4. При збереженні або публікації сторінки в адмінці кеш для цього `slug` та `sitemap.xml` **миттєво інвалідується**.

---

## 5. Безпека (Security by Design)

- **Адмін-панель:** HTTP-only `Secure` `SameSite=Lax` cookie-сесії в Redis, хешування паролів `Argon2id`, CSRF-токен для всіх `POST/PUT/DELETE` форм, обмеження спроб входу.
- **Форми заявок:** Rate limiting по IP у Redis + приховане honeypot-поле + перевірка часу заповнення форми (захист від ботів без дратівливої CAPTCHA).
- **URL Checker (лід-магніт):** Захист від SSRF — резолвінг DNS перед запитом і сувора заборона приватних/loopback/link-local діапазонів (`127.0.0.0/8`, `10.0.0.0/8`, `169.254.0.0/16`, `172.16.0.0/12`, `192.168.0.0/16`, `::1`, `fc00::/7`), жорсткі таймаути (5 с), ліміт редиректів (3) і розміру тіла (1 МБ).
- **HTTP Security Headers (Caddy / Middleware):** `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, збалансована `Content-Security-Policy`.
