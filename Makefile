.PHONY: test-integration evaluate-retrieval

INCIDENTLENS_DB_PORT ?= 5433

test-integration:
	INCIDENTLENS_DB_PORT=$(INCIDENTLENS_DB_PORT) docker compose up -d db
	docker compose run --rm --no-deps api ../.venv/bin/alembic upgrade head
	TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:$(INCIDENTLENS_DB_PORT)/incidentlens PYTHONPATH=backend uv run pytest tests/integration -q

EVAL_REPETITIONS ?= 5
EVAL_OUTPUT ?= docs/evaluation/results/retrieval-benchmark-v1.json

evaluate-retrieval:
	@test -n "$(TEST_DATABASE_URL)" || (echo "Set TEST_DATABASE_URL to an isolated PostgreSQL database" >&2; exit 2)
	TEST_DATABASE_URL="$(TEST_DATABASE_URL)" PYTHONPATH=backend uv run python scripts/evaluate_retrieval.py --repetitions "$(EVAL_REPETITIONS)" --output "$(EVAL_OUTPUT)"
