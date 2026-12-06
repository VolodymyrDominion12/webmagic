.PHONY: up down logs shell lint format typecheck test migrate seed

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
