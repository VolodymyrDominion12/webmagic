.PHONY: up up-d down logs lint format typecheck test migrate seed prod-up prod-logs deploy-edge backup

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

# Edge VPS with the shared Caddy reverse proxy (`edge` Docker network).
# Override for another host/user/dir, e.g. `make deploy-edge DEPLOY_HOST=root@webmagic.tech`.
DEPLOY_HOST ?= deploy@webmagic.tech
DEPLOY_DIR ?= /opt/webmagic
DEPLOY_SSH ?= ssh

# The SSR page cache is cleared after restarting so template/content changes are visible immediately.
deploy-edge:
	rsync -avz --delete -e '$(DEPLOY_SSH)' \
	  --exclude '.git' --exclude '.venv' \
	  --exclude '.env' --exclude '.env.local' --exclude '.env.production' \
	  --exclude '__pycache__' \
	  --exclude '.pytest_cache' --exclude '.mypy_cache' --exclude '.ruff_cache' \
	  --exclude '.idea' --exclude '.vscode' --exclude '.DS_Store' \
	  --exclude 'src/webmagic/static/uploads/*' \
	  ./ $(DEPLOY_HOST):$(DEPLOY_DIR)/
	$(DEPLOY_SSH) $(DEPLOY_HOST) 'cd $(DEPLOY_DIR) && docker compose -f docker-compose.edge.yml up -d --build'
	$(DEPLOY_SSH) $(DEPLOY_HOST) 'cd $(DEPLOY_DIR) && docker compose -f docker-compose.edge.yml exec -T redis sh -c "redis-cli --scan --pattern \"ssr:*\" | xargs -r redis-cli del"'

backup:
	./docker/backup_postgres.sh
