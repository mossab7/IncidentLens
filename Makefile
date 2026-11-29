.PHONY: test-integration

test-integration:
	docker compose up -d db
	docker compose run --rm --no-deps api ../.venv/bin/alembic upgrade head
	TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:5433/incidentlens PYTHONPATH=backend uv run pytest tests/integration -q
