# Post-integration verification — `91f70cdedad0c3934a8e74024dc561ae80a1291c`

- Integration branch: `feat/phase2-planning`.
- Accepted source candidate: `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480`; it is the second parent of the merge commit. Rejected candidate `b4a5c078a4a07eae69affcc011a7c88d869d891c` is not an ancestor.
- Full command: `timeout 1200 ./scripts/verify.sh`.
- Exit code: 0; started 2026-12-01 16:04:16 UTC, finished 2026-12-01 16:06:44 UTC.
- Results: Ruff and format checks passed; mypy passed for 33 source files; 111 unit tests passed; 40 PostgreSQL integration tests passed; frontend lint/typecheck/build passed; Compose config/build passed; actual Playwright E2E 2 passed; agent setup check passed.
- Isolated network configuration: product/integration network `10.242.22.0/24`, E2E network `10.242.23.0/24`; ports DB 5552, E2E DB 15552, API 18042, frontend 15182. Docker wrapper only injects task-local Compose network overrides; no daemon or global settings changed.
- Scoped `docker compose down --remove-orphans` for project `ilp4-sec-postintegration` exited 0, removing only its PostgreSQL container and network; volume and images retained. The E2E script removed its own temporary project network/container/volume through its repository-defined trap.
- Full command output is preserved in `full-verify.log.gz`; network overrides and wrapper are included here.
