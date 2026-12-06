.PHONY: up up-d down logs lint format typecheck test migrate seed prod-up prod-logs backup

up:
	docker compose up --build

up-d:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f app

lint:
	uv run ruff check src tests

format:
	uv run ruff format src tests

typecheck:
	uv run mypy src

test:
	uv run pytest -v

migrate:
	uv run alembic upgrade head

seed:
	uv run python -m webmagic.services.seed

prod-up:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d

prod-logs:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f app caddy

backup:
	./docker/backup_postgres.sh
