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

---

## 7. Edge-деплой (спільний Caddy на VPS)

Якщо `webmagic.tech` уже обслуговується спільним Caddy на edge-VPS (Docker-мережа `edge`), деплойте через `make deploy-edge`, а не `make prod-up`: `prod-up` піднімає власний Caddy, який займе порти 80/443 і конфліктуватиме з edge-Caddy, тоді як `docker-compose.edge.yml` не публікує порти назовні й лише підключає `webmagic_app` до мережі `edge`.

**Параметри Make.** Типово деплой іде на `deploy@webmagic.tech` (A-запис `94.72.140.142`) у теку `/opt/webmagic`:

| Змінна | За замовчуванням | Призначення |
| :--- | :--- | :--- |
| `DEPLOY_HOST` | `deploy@webmagic.tech` | SSH-користувач і хост |
| `DEPLOY_DIR` | `/opt/webmagic` | Тека проєкту на сервері |
| `DEPLOY_SSH` | `ssh` | SSH-команда для `rsync -e` і віддалених викликів |

Перевірити фактичні значення: `grep -n 'DEPLOY_' Makefile` або `make -n deploy-edge` (покаже команди з підставленими змінними). Перевизначити на один запуск:

```bash
make deploy-edge DEPLOY_HOST=deploy@94.72.140.142
make deploy-edge DEPLOY_DIR=/srv/webmagic
make deploy-edge DEPLOY_SSH='ssh -p 2222'
```

`DEPLOY_SSH` потрібен лише для нестандартного SSH-порту чи іншого клієнта; ключ і аліаси зручніше описати в `~/.ssh/config`.

> **Помилка `ssh: Could not resolve hostname webmagic`:** раніше Makefile використовував SSH-аліас `webmagic`, якого немає в `~/.ssh/config`. Тепер використовується повна адреса `deploy@webmagic.tech`, тому аліас не потрібен.

**Що робить `make deploy-edge`:**

1. `rsync -avz --delete` копіює проєкт у `$(DEPLOY_HOST):$(DEPLOY_DIR)/`, виключаючи `.git`, `.venv`, `.env`, `.env.local`, `.env.production`, кеші (`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`), `.idea`, `.vscode`, `.DS_Store` і `src/webmagic/static/uploads/*`. Виключені шляхи не видаляються на сервері, тож серверний `.env` і завантаження лишаються на місці. Натомість будь-який файл на сервері, якого немає в репозиторії й немає в списку виключень, буде **видалено** (`--delete`) — перед першим деплоєм перевірте `ls -la /opt/webmagic`.
2. По SSH виконується `cd $(DEPLOY_DIR) && docker compose -f docker-compose.edge.yml up -d --build`: перебудова образу й запуск `webmagic_app`, PostgreSQL та Redis.
3. Після старту очищається SSR-кеш сторінок і sitemap у Redis (`ssr:*`), щоб нові шаблони й міграції були видні одразу, а не через TTL кешу (1 год).

**Передумови на сервері (один раз):**

- `/opt/webmagic/.env` (або `$(DEPLOY_DIR)/.env`) уже створений і заповнений — див. розділ 2. `rsync` виключає `.env`, тому локальний файл не потрапляє на сервер; без серверного `.env` контейнер не стартує (`env_file` з `required: true`).
- Існує зовнішня Docker-мережа `edge`: `docker network create edge`, якщо її ще немає (`docker network ls`). `docker-compose.edge.yml` підключає до неї лише `webmagic_app`; PostgreSQL і Redis лишаються в приватній мережі проєкту.
- Спільний edge-Caddy підключений до мережі `edge` і проксіює `webmagic.tech` → `webmagic_app:8000`. Його конфігурація та TLS-сертифікати живуть поза цим репозиторієм.
- На сервері встановлені Docker і Compose plugin, а також `rsync` (локально `rsync` теж потрібен).
- Користувач `deploy` має писати в `/opt/webmagic` (`chown -R deploy:deploy /opt/webmagic`) і запускати Docker без sudo (зазвичай `usermod -aG docker deploy`). Інакше використовуйте `DEPLOY_HOST=root@webmagic.tech`.
- Якщо на VPS ще працює старий автономний стек (`make prod-up`), його треба зупинити до переходу на edge: `docker compose -f docker-compose.yml -f docker-compose.prod.yml down`. Інакше старий `webmagic_caddy` може лишитися займати порти 80/443; перевірте `docker ps`.

**Локальні SSH-передумови:**

- SSH-ключ користувача `deploy` на сервері додано до `~/.ssh/authorized_keys`. Перевірка: `ssh deploy@webmagic.tech 'docker ps'`; перше підключення додає хост у `~/.ssh/known_hosts` (переконайтеся, що відбиток збігається з сервером). Для неінтерактивного запуску заздалегідь додайте хост через `ssh-keyscan webmagic.tech >> ~/.ssh/known_hosts` або передайте `DEPLOY_SSH='ssh -o StrictHostKeyChecking=accept-new'`.
- Якщо SSH не проходить, почніть із `ssh -v deploy@webmagic.tech` і перевірки `DEPLOY_HOST`: доки SSH не працює, `rsync` також не виконається.
- На VPS працює fail2ban для `sshd`: 5 невдалих спроб за 10 хв → бан IP на 1 год. Не перебирайте SSH-користувачів чи ключі; якщо IP заблоковано, розбаньте з консолі провайдера: `sudo fail2ban-client set sshd unbanip <IP>`.

**Перевірка після деплою:**

```bash
curl -fsS https://webmagic.tech/health
curl -sS -D - -o /dev/null https://webmagic.tech/ | grep -i x-cache   # одразу після деплою: MISS
ssh deploy@webmagic.tech 'cd /opt/webmagic && docker compose -f docker-compose.edge.yml ps'
ssh deploy@webmagic.tech 'cd /opt/webmagic && docker compose -f docker-compose.edge.yml logs --tail=100 app'
```

Міграції застосовуються автоматично під час старту `app` (`alembic upgrade head` перед `uvicorn`), окремо їх запускати не потрібно. Перед першим edge-деплоєм наявної БД зробіть бекап (розділ 4) і перевірте поточну ревізію: `docker compose -f docker-compose.edge.yml exec app alembic current`. Автоматичний `upgrade head` розраховує на наявну таблицю `alembic_version`; якщо її немає, він намагатиметься створити вже наявні таблиці. Для нової порожньої бази один раз наповніть її даними:

```bash
ssh deploy@webmagic.tech 'cd /opt/webmagic && docker compose -f docker-compose.edge.yml exec app \
  python -m webmagic.services.seed'
```

Якщо `curl` повертає `502 Bad Gateway`, перевірте, що `webmagic_app` підключений до мережі `edge` (`docker network inspect edge`) і що спільний Caddy проксіює саме на `webmagic_app:8000`.
