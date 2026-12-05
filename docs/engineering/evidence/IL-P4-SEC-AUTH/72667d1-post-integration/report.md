# Post-integration verification — production auth

- Integrated candidate: `c3ab51fc3cefa574940754036639d9d823755a3a` (exact second parent of merge `72667d18bb583e6a821c68c842b7bdf5f2c9a458`).
- Verification tree: `72667d1` (`feat/phase2-planning` before this evidence-only commit).
- `timeout 1200 ./scripts/verify.sh`: **PASS**, exit 0, 2026-12-01 00:56:29–00:58:05 UTC. The gate passed Ruff/format/mypy, 111 unit tests, 35 PostgreSQL integration tests, frontend lint/type/build, Compose config/build, two generic Playwright journeys and workflow docs.
- Compose used explicitly isolated networks: `10.241.20.0/24` for integration project and `10.241.21.0/24` for `incidentlens-e2e`, with dedicated ports through the temporary Docker wrapper; source candidate unchanged.
- Task-owned post-integration DB container and network were stopped/removed with scoped Compose down; volume retained. Full raw log is `verify.log.gz`; `commands.log` records exact invocation and exit timestamps.
