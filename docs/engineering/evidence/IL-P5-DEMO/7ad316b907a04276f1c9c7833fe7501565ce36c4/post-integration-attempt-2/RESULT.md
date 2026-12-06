# Independent exact-SHA full-gate report

**Result: PASS.**

- Candidate SHA before and after: `7ad316b907a04276f1c9c7833fe7501565ce36c4`.
- Fresh detached worktree: `/tmp/incidentlens-p5-demo-7ad-rerun-20261205`; `git status --porcelain` was empty after verification.
- Command: `timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh`.
- Environment: Compose project `il7fresh7d`; database port `53817`; short E2E prefix `il7fresh`. Database/provider credential variables inherited from the host were removed; the gate generated its own isolated test database URL.
- Start/end: `2026-12-05T22:10:29Z`–`2026-12-05T22:19:46Z`; exit code `0`.
- The gate passed all stages listed in `stage-results.md`, including 224 backend unit tests, 84 real PostgreSQL integration tests, 24 primary Playwright tests, all Grafana tests, the seven-scenario demo, telemetry/model outage browser scenarios, interactive host-origin browser regression, and agent setup validation.
- The previous exact-SHA run’s Grafana hang did not recur. Its original root cause remains **unresolved**; this PASS is evidence that the exact candidate completed successfully on a fresh isolated run, not proof of the cause. No product repair was made or consumed.
- Cleanup removed the run-owned containers and networks; the run-owned database volume `il7fresh7d_postgres_data` was preserved.
- Full redacted log: `verify-redacted.log`; run metadata: `run-metadata.txt`; stage summary: `stage-results.md`. The raw verbose log is retained locally at `verify.log` and is not intended for publication because it includes a disposable test database URL.
- The exact integration SHA’s independent reviewer approval remains recorded separately at `docs/engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/reviewer/REPORT.md`. Reviewer ancestry findings should be read from that report.
