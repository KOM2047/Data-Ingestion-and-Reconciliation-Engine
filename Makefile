.PHONY: build up down reset generate ingest force-reload transform run-all audit-report test healthcheck psql lint

build:
	docker compose build pipeline

up:
	docker compose up -d postgres

down:
	docker compose down

reset:
	docker compose down -v

healthcheck:
	docker compose run --rm pipeline healthcheck

generate:
	docker compose run --rm pipeline generate

ingest:
	docker compose run --rm pipeline ingest

force-reload:
	docker compose run --rm pipeline ingest --force-reload

transform:
	docker compose run --rm pipeline transform

run-all:
	docker compose run --rm pipeline run-all

audit-report:
	docker compose run --rm pipeline audit-report

test:
	docker compose run --rm pipeline test

lint:
	docker compose run --rm --entrypoint ruff pipeline check src tests

psql:
	docker compose exec postgres psql -U $${PGUSER:-reconcile_user} -d $${PGDATABASE:-reconciliation_engine}
