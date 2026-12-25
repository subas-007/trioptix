# Trioptix developer commands (Spec §15.1). Run from the repository root.
SHELL := /bin/sh
COMPOSE := COMPOSE_BAKE=false docker compose
DEV_ENV := DJANGO_DEBUG=True DB_HOST=localhost DB_PORT=5432

.PHONY: env setup db migrate seed dev test test-backend test-frontend e2e uat up down logs schema lint backup restore test-backup
# The UAT dry run's own stack (project triouat, https://localhost:9443): never the one on :8443.
UAT_COMPOSE := $(COMPOSE) -p triouat -f docker-compose.yml -f frontend/uat/compose.uat.yml

env:  ## create .env from .env.example with random secrets (needs only a POSIX shell); keeps an existing one
	@[ -f .env ] || { \
	  rnd() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$$1"; }; \
	  sed -e "s|^DJANGO_SECRET_KEY=change-me|DJANGO_SECRET_KEY=$$(rnd 50)|" \
	      -e "s|^POSTGRES_PASSWORD=change-me|POSTGRES_PASSWORD=$$(rnd 32)|" \
	      -e "s|^DEMO_PASSWORD=change-me|DEMO_PASSWORD=Demo-$$(rnd 16)|" .env.example > .env; \
	  echo "Created .env with random secrets. The demo users' password is DEMO_PASSWORD in .env."; }

setup: env  ## install backend and frontend dependencies (for development), create .env
	cd backend && uv sync
	@if [ -d frontend ]; then cd frontend && pnpm install; fi

db:  ## start postgres only (published on 127.0.0.1:5432 for local dev)
	$(COMPOSE) -f docker-compose.yml -f docker-compose.dev.yml up -d --wait postgres

migrate: db  ## needs postgres: a fresh clone runs `make setup migrate up`
	cd backend && set -a && . ../.env && set +a && $(DEV_ENV) uv run python manage.py migrate

seed:  ## demo data: two "Demo –" domains, needs DEMO_DATA_ENABLED and DEMO_PASSWORD
	$(COMPOSE) exec backend python manage.py seed_demo --reset

dev:  ## backend :8000 + frontend :5173
	cd backend && set -a && . ../.env && set +a && $(DEV_ENV) uv run python manage.py runserver 8000 & \
	cd frontend && PUBLIC_BACKEND_API_URL=http://localhost:8000/api pnpm dev --port 5173

test: test-backend test-frontend

test-backend:
	cd backend && set -a && . ../.env && set +a && $(DEV_ENV) uv run pytest --cov=. --cov-fail-under=75

test-frontend:
	cd frontend && pnpm run test:unit -- --run

e2e: env  ## the Playwright flows (axe included); needs E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD
	E2E_CLOCK_ENABLED=True $(COMPOSE) up -d --build --wait && cd frontend && pnpm exec playwright test

uat: env  ## UAT dry run of docs/10 on a FRESH separate stack (:9443), log in docs/uat/uat-log.md, stack removed
	$(UAT_COMPOSE) down -v
	E2E_CLOCK_ENABLED=True $(UAT_COMPOSE) up -d --build --wait
	cd frontend && set -a && . ../.env && set +a && export COMPOSE_BAKE=false && \
	  E2E_BASE_URL=https://localhost:9443 UAT_DEMO_PASSWORD="$$DEMO_PASSWORD" \
	  UAT_COMPOSE="docker compose -p triouat -f ../docker-compose.yml -f uat/compose.uat.yml" \
	  pnpm exec playwright test -c playwright.uat.config.ts; status=$$?; \
	  E2E_BASE_URL=https://localhost:9443 node uat/report.ts; \
	  cd .. && $(UAT_COMPOSE) down -v; exit $$status

up: env  ## full stack behind Caddy on https://localhost:8443
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f --tail=100

backup:  ## P2-1: database, evidence files and manifest of the running stack, in backups/<UTC time>/
	sh scripts/backup.sh $(DIR)

restore:  ## P2-1: REPLACES the stack's data with BACKUP=backups/<dir> (asks first; checks it first)
	@[ -n "$(BACKUP)" ] || { echo "usage: make restore BACKUP=backups/<dir>"; exit 1; }
	sh scripts/restore.sh $(BACKUP)

test-backup:  ## P2-1: back up, wipe, restore and compare, on a separate stack (project triobackup)
	sh scripts/test_backup.sh

schema:  ## export OpenAPI to docs/openapi.yaml
	cd backend && $(DEV_ENV) DJANGO_SECRET_KEY=schema-only uv run python manage.py spectacular --validate --fail-on-warn --file ../docs/openapi.yaml

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && $(DEV_ENV) uv run mypy .
	@if [ -d frontend ]; then cd frontend && pnpm run lint && pnpm run check; fi
