# Post-integration full verification

- Result: **PASS**
- Exact integrated tree SHA: `5361802c207ca6e07911b546c782aced4f92ac0f`
- Product squash commit: `0dc7df40cddcbd8dd65dd504935f3df8085ffd3c`
- Authoritative branch: `feat/phase2-planning`
- Command: `timeout 1200 ./scripts/verify.sh`
- Exit code: `0`
- Start/end UTC: `2026-12-05T14:09:12Z` / `2026-12-05T14:14:38Z`
- Tester: fresh independent post-integration execution in `/tmp/incidentlens-p4-roles-postgate-5361802`; worktree clean at exact SHA.
- All 14 stages passed: formatter, Ruff, strict mypy, 133 unit tests, 67 PostgreSQL integration tests, frontend install/lint/typecheck/build, Compose config/build, 24 primary Playwright tests, 7 PostgreSQL role authorization tests, Grafana browser specs 1+1+2, and `verify-agent-setup.sh`.
- Owned Compose projects, containers, networks, volumes, and image tags were cleaned; post-cleanup inventory is empty.
- The unit-test output includes a non-failing pending-task warning from `test_real_read_timeout_is_enforced`; all 133 unit tests passed and the full gate exited 0.
- The full log redacts local test-DSN credentials and removes terminal control/padding only. See `full-gate.log`, `stage-results.txt`, `verify-run-metadata.txt`, and `post-cleanup-check.txt`.
- Exact source diff review is at the candidate evidence directory for `4671988db098a895c7b302993c041b3e87f71274`; it approved the full 46-path diff with no findings. The integrated source paths byte-match that exact reviewed/tested candidate. The post-integration full gate verifies the resulting integrated SHA.
