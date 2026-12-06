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

deploy-edge:
	rsync -avz --delete \
	  --exclude '.git' --exclude '.venv' --exclude '.env' --exclude '__pycache__' \
	  --exclude '.pytest_cache' --exclude '.mypy_cache' --exclude '.ruff_cache' \
	  --exclude 'src/webmagic/static/uploads/*' \
	  ./ webmagic:/opt/webmagic/
	ssh webmagic 'cd /opt/webmagic && docker compose -f docker-compose.edge.yml up -d --build'

backup:
	./docker/backup_postgres.sh
