# Quality gates

`scripts/verify.sh` is mandatory before integration. It runs backend formatting, lint, typing,
unit tests, real-Postgres integration tests, Compose validation/build, frontend build, and
workflow-document validation. A missing tool or failed command fails the gate. Phase 1 remains
blocked on `IL-P1-VERIFY`; skipped checks are not passing checks.

Latest execution (2026-11-29) was intentionally not bypassed: formatting and lint passed, then
`mypy` failed with `TelemetryProvider has no attribute name` at `backend/app/investigation.py:29`.
Because `verify.sh` uses `set -e`, tests, Compose validation/build, and the documentation check
did not run. This is recorded as a Phase 1 remediation item, not a passing result.
