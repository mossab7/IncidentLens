.PHONY: test-integration

INCIDENTLENS_DB_PORT ?= 5433

test-integration:
	INCIDENTLENS_DB_PORT=$(INCIDENTLENS_DB_PORT) docker compose up -d db
	docker compose run --rm --no-deps api ../.venv/bin/alembic upgrade head
	TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:$(INCIDENTLENS_DB_PORT)/incidentlens PYTHONPATH=backend uv run pytest tests/integration -q
