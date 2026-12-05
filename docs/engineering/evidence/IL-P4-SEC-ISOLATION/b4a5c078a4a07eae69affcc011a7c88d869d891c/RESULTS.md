# Rejected candidate evidence — `b4a5c078a4a07eae69affcc011a7c88d869d891c`

Exact base: `fa7a60e58ab2d61e88678913ce34989126dcbe24`.

- Implementer: PostgreSQL integration 37 passed; migration lifecycle 2 passed; Ruff, formatting, mypy, and diff hygiene passed.
- Independent tester: FAIL. Unit 111 and PostgreSQL integration 37 passed; backend/static/frontend checks passed. Focused integration setup failed because `TEST_DATABASE_URL` was unset. Full `timeout 1200 ./scripts/verify.sh` exited 1 when `run-e2e.sh` could not create `incidentlens-e2e_default` due to overlapping Docker address pools.
- Independent reviewer: CHANGES_REQUIRED, MEDIUM finding for missing actual stream-content isolation, chat citation access isolation, webhook mapping regressions, and workspace-selection attempt regressions. Composite constraints and migration lifecycle were approved.
- This candidate remains rejected and unmerged. Full reviewer details are in `reviewer.md`; exact tester command output is in `tester-run.log.gz`.
- The failed `run-e2e.sh` trap removed only its just-created disposable `incidentlens-e2e_postgres_data` volume while cleaning its failed project. No image or unrelated volume was pruned. The tester's later scoped Compose down removed its DB container/network.
