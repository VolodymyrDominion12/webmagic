# WebMagic (`webmagic.tech`)

SEO-орієнтована платформа та модульний конструктор лендінгів під болі малого й середнього бізнесу.

**Стек:** Python 3.12 · FastAPI · PostgreSQL 16 · Redis 7 · Jinja2 (SSR) + HTMX + Alpine.js + Tailwind CSS · Docker + Caddy.  
**Підхід до розробки:** Spec-Driven Development (SDD).

## Документація та специфікації

- [Дорожня карта (Roadmap)](docs/roadmap.md)
- [Архітектура системи](docs/architecture.md)
- [Інструкція продакшен-деплою (`webmagic.tech`)](docs/deploy.md)
- [ADR-001: Вибір SEO-фронтенду](docs/adr/001-frontend-ssr-stack.md)
- [Реєстр специфікацій (`specs/`)](specs/README.md)

## Швидкий старт (локальна розробка)

```bash
cp .env.example .env
docker compose up --build
```

Після запуску сервіс доступний на `http://localhost:8000/health`.

## Корисні команди

```bash
make up          # Підняти стек у Docker
make down        # Зупинити контейнери
make logs        # Переглянути логи app
make lint        # Перевірка коду (ruff)
make test        # Запуск pytest
```
