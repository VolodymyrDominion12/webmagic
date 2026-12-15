# Продакшен-деплой та запуск `webmagic.tech`

Покроковий чеклист для розгортання платформи WebMagic на Linux VPS (Ubuntu 24.04 / Debian 12, достатньо 1–2 vCPU, 2 GB RAM, 20 GB NVMe).

---

## 1. Налаштування DNS для `webmagic.tech`

У панелі вашого реєстратора домену додайте записи:

| Тип | Ім'я | Значення |
| :--- | :--- | :--- |
| `A` | `@` | `<IP_вашого_VPS>` |
| `A` | `www` | `<IP_вашого_VPS>` |

Caddy автоматично отримає SSL-сертифікат Let's Encrypt і налаштує 301-редирект `www.webmagic.tech` → `https://webmagic.tech`.

---

## 2. Підготовка `.env` на сервері

```bash
cp .env.example .env
```

Обов'язково замініть у `.env`:
- `APP_ENV=production`
- `SITE_BASE_URL=https://webmagic.tech`
- `SECRET_KEY` — згенеруйте випадковий ключ: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
- `POSTGRES_PASSWORD` та синхронно оновіть пароль у `DATABASE_URL`
- `ADMIN_EMAIL` та надійний `ADMIN_PASSWORD`
- `CONTACT_TELEGRAM_URL` — ваше реальне посилання в Telegram (напр. `https://t.me/your_handle`)
- `TELEGRAM_BOT_TOKEN` і `TELEGRAM_CHAT_ID` — для миттєвих заявок у Telegram
- `AI_PROVIDER=gemini`, `AI_API_KEY=...`, `AI_MODEL=gemini-2.5-flash` (для AI-генератора лендінгів)

---

## 3. Запуск у Docker (Production)

```bash
# Піднімає PostgreSQL 16, Redis 7, FastAPI (2 воркери + автозапуск alembic upgrade head) та Caddy (HTTPS)
make prod-up

# Заповнити базу 5 базовими лендінгами, головною та адміном (ідемпотентно)
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec app \
  python -m webmagic.services.seed

# Перевірити стан
curl -fsS https://webmagic.tech/health
```

> **Безпека:** У `docker-compose.prod.yml` порти `5432` (PostgreSQL), `6379` (Redis) та `8000` (FastAPI) **не публікуються назовні** — весь зовнішній трафік проходить лише через Caddy (`80`/`443`).

---

## 4. Автоматичні щоденні бекапи PostgreSQL

```bash
chmod +x /opt/webmagic/docker/backup_postgres.sh

# Тестовий бекап
/opt/webmagic/docker/backup_postgres.sh

# Додати в cron (щодня о 03:30 UTC, зберігання 14 днів)
(crontab -l 2>/dev/null; echo "30 3 * * * /opt/webmagic/docker/backup_postgres.sh >> /var/log/webmagic-backup.log 2>&1") | crontab -
```

---

## 5. SEO-запуск після деплою

1. **Google Search Console:** додайте ресурс `https://webmagic.tech` (через DNS TXT запис) і відправте карту сайту `https://webmagic.tech/sitemap.xml`.
2. **Google Rich Results Test:** перевірте `https://webmagic.tech/likuvannya-sajtiv-vid-virusiv` — мають розпізнатися `FAQPage`, `BreadcrumbList`, `Service`.
3. **PageSpeed Insights:** перевірте мобільну й десктопну версії (цільовий показник ≥ 95/100).
4. **Перевірка воронки:** виконайте тестову експрес-перевірку URL на сторінці та надішліть тестову заявку — переконайтеся, що сповіщення прийшло в Telegram, а лід з'явився в `https://webmagic.tech/admin/leads`.

## 6. Аналітика та атрибуція заявок

**Без зовнішніх сервісів.** Кожна заявка зберігає `entry_cta` (в `leads.utm_json`) — останню кнопку,
яку відвідувач натиснув перед формою, у форматі `<блок> · <текст кнопки>`, наприклад
`help-now · Терміново отримати допомогу`. Видно в адмінці (`/admin/leads`, колонка «Джерело») і в
Telegram-сповіщенні (рядок «Кнопка»). Якщо кнопку не натискали — `direct`.

**Зовнішня аналітика (необов'язково)** вмикається у `.env`:

```bash
ANALYTICS_PROVIDER=ga4        # або plausible
ANALYTICS_ID=G-XXXXXXXXXX     # для plausible — домен сайту, напр. webmagic.tech
```

Без цих змінних жоден сторонній скрипт не завантажується. `webmagic.js` надсилає події
в `window.dataLayer` / `gtag` (GA4, GTM) і в `window.plausible`:

| Подія | Коли | Параметри |
|---|---|---|
| `cta_click` | клік по кнопці або картці послуги | `cta_area` (id блоку або header / footer / mobile-sticky), `cta_text`, `cta_href` |
| `telegram_click` | клік по посиланню на Telegram | ті самі |
| `audit_check_submit` | запуск експрес-перевірки сайту | `cta_area` |
| `lead_form_submit` | відправка форми заявки | `entry_cta` |
| `generate_lead` | заявку успішно прийнято | `entry_cta` |

У GA4 позначте `generate_lead` як ключову подію (конверсію). Для Plausible додайте його як ціль (Goal).
