# Quality gates

`scripts/verify.sh` is mandatory before integration. It runs backend formatting, lint, typing,
unit tests, real-Postgres integration tests, Compose validation/build, frontend build, and
workflow-document validation. A missing tool or failed command fails the gate. Phase 1 remains
blocked on `IL-P1-VERIFY`; skipped checks are not passing checks.
