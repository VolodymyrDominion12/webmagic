# SPEC-003: SEO-рушій, SSR-контракт, JSON-LD та Core Web Vitals

- **Статус:** `IMPLEMENTED`
- **Фаза Roadmap:** Phase 1
- **Залежності:** `SPEC-001`, `SPEC-002`
- **Останнє оновлення:** 2026-12-06

---

## 1. Мета та контекст

Головний канал залучення клієнтів для `webmagic.tech` — органічний пошук Google та висококонверсійний контекстний трафік (Google Ads, де Quality Score напряму залежить від швидкості та релевантності посадкової сторінки). Ця специфікація визначає **обов'язкові технічні SEO-інваріанти**, що перевіряються автоматизованими тестами.

---

## 2. URL-архітектура та канонічність

- Канонічний домен: **`https://webmagic.tech`** (без `www`, без trailing slash для внутрішніх сторінок).
- **Caddy-редиректи (301):**
  - `http://webmagic.tech/*` → `https://webmagic.tech/*`
  - `https://www.webmagic.tech/*` → `https://webmagic.tech/*`
  - `/some-page/` → `/some-page` (усунення дублів через trailing slash).
- Структура локалей:
  - Українська (основна, default): `/`, `/likuvannya-sajtiv-vid-virusiv`, `/audit-sajtu`
  - Англійська (за потреби в майбутньому): `/en/`, `/en/website-malware-removal`
- Кожна сторінка зобов'язана мати `<link rel="canonical" href="...">`.
- Якщо у сторінки є переклади зі спільним `translation_group_id`, у `<head>` автоматично додаються `<link rel="alternate" hreflang="uk" ...>`, `hreflang="en"` та `hreflang="x-default"`.

---

## 3. Обов'язковий `<head>` контракт кожної публічної сторінки

1. `<html lang="uk">` (відповідно до `page.locale`).
2. `<meta charset="utf-8">` та `<meta name="viewport" content="width=device-width, initial-scale=1">`.
3. `<title>{{ page.seo_title }}</title>` — унікальний, не порожній.
4. `<meta name="description" content="{{ page.seo_description }}">`.
5. `<meta name="robots" content="{{ page.seo_robots }}">` (для `draft` або preview-маршрутів примусово `noindex, nofollow` + заголовок `X-Robots-Tag: noindex, nofollow`).
6. OpenGraph + Twitter Card:
   - `og:type` (`website`), `og:site_name` (`WebMagic`), `og:locale` (`uk_UA`), `og:title`, `og:description`, `og:url`, `og:image`.
   - `twitter:card` (`summary_large_image`).
7. Структуровані дані **JSON-LD (`<script type="application/ld+json">`)**.

---

## 4. Автогенерація Schema.org JSON-LD

`SEOEngine` формує граф `@graph` у JSON-LD для кожної опублікованої сторінки:

1. **`Organization` / `ProfessionalService`** (глобально на сайті): назва `WebMagic`, URL `https://webmagic.tech`, контакт, зона обслуговування (`Ukraine`, `Worldwide`).
2. **`BreadcrumbList`** (на всіх внутрішніх лендінгах): `Головна` → `Назва лендінгу`.
3. **`Service`** (для сторінок із `page_type = 'landing'`): `name`, `description`, `provider`, `areaServed`, опціонально `offers` (якщо задано в `schema_service_json` або блоці `pricing`).
4. **`FAQPage`** (автоматично, якщо на сторінці є видимий блок типу `faq` з ≥1 питанням): усі пари `Question` / `AcceptedAnswer`.

---

## 5. `sitemap.xml` та `robots.txt`

### `GET /sitemap.xml`
- Динамічно генерується з PostgreSQL (кешується в Redis, інвалідується при публікації/оновленні сторінки).
- Включає **тільки** сторінки зі `status = 'published'` та `seo_robots` без `noindex`.
- Для кожного `<url>`: `<loc>`, `<lastmod>` (ISO-8601 з `updated_at`), `<priority>`.
- `Content-Type: application/xml; charset=utf-8`.

### `GET /robots.txt`
```text
User-agent: *
Allow: /
Disallow: /admin/
Disallow: /api/

Sitemap: https://webmagic.tech/sitemap.xml
```

---

## 6. Бюджет продуктивності (Core Web Vitals)

| Метрика | Цільовий поріг | Як забезпечуємо |
| :--- | :--- | :--- |
| **TTFB** | < 100 мс (кеш), < 250 мс (miss) | Redis SSR HTML cache + легкий PostgreSQL-запит з eager loading |
| **LCP** | < 1.5 с (мобільний) | Інлайн критичних шрифтів/стилів або `font-display: swap`, WebP із `fetchpriority="high"` |
| **CLS** | 0.00 (до 0.05) | Обов'язкові `width` та `height` на всіх `<img>`, відсутність пізніх банерів |
| **Загальний JS на публічній сторінці** | < 25 KB (gzipped) | Тільки HTMX + Alpine.js із `defer`, нуль важких бандлів |
| **Lighthouse SEO & Performance** | ≥ 95 / 100 | Перевірка перед релізом кожного нового блоку |

---

## 7. Семантична HTML-ієрархія

- Рівно **один** `<h1>` на сторінці.
- Наявність семантичних тегів `<header>`, `<main>`, `<section>`, `<footer>`, `<nav>`.
- Усі інтерактивні елементи мають коректні `aria-label` та контрастність не нижче WCAG AA.

---

## 8. Критерії приймання (Acceptance Criteria)

- [ ] **AC-1:** Автотест перевіряє, що кожна опублікована сторінка містить рівно один `<h1>`, не порожній `<title>`, `<meta name="description">`, `<link rel="canonical">` та валідний JSON у `<script type="application/ld+json">`.
- [ ] **AC-2:** Сторінка з видимим блоком `faq` містить у JSON-LD об'єкт `@type: "FAQPage"` з усіма питаннями блоку; прихований (`is_visible=false`) блок `faq` у JSON-LD не потрапляє.
- [ ] **AC-3:** Чернетка (`status='draft'`) повертає `404` на публічному маршруті та відсутня у `/sitemap.xml`.
- [ ] **AC-4:** Запит на шлях із таблиці `redirects` повертає `301` із точним `Location`.
- [ ] **AC-5:** Прев'ю в адмінці (`/admin/preview/{id}`) завжди повертає `X-Robots-Tag: noindex, nofollow`.
