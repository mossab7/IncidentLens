# Quality gates

The full repository gate is `./scripts/verify.sh`. It runs backend formatting, lint and
strict typing; unit tests; real-PostgreSQL integration tests; frontend checks and build;
Compose validation and builds; real browser E2E; Grafana checks; the instrumented demo; and
agent-setup verification. A missing tool, skipped required stage, or nonzero command is not
a pass. Run with a bounded timeout, for example:

```bash
timeout 1200 ./scripts/verify.sh
```

## Latest accepted product evidence

The independent tester ran the complete gate against exact product SHA
`7ad316b907a04276f1c9c7833fe7501565ce36c4`:

```text
timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh
exit code: 0
2026-12-05T22:10:29Z to 2026-12-05T22:19:46Z
```

The [gate report](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/RESULT.md),
[redacted log](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/verify-redacted.log),
and [stage summary](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/stage-results.md)
are included in the product evidence tree. Independent exact-SHA review is recorded in
the [review report](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/reviewer/REPORT.md).

An earlier full-gate attempt on the same SHA exited 137 during Grafana E2E without an
assertion result. A focused Grafana run and a fresh full-gate rerun passed. The first
attempt's cause remains unresolved; see the
[first-run report](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-1/report.md).

## Historical pre-remediation result

The 2026-11-29 baseline failed strict mypy at
`backend/app/investigation.py:29` with a `TelemetryProvider` contract error. That historical
failure was repaired and is superseded by the accepted Phase 1 integration and later full
gates above. It is retained here to explain the old verification record; it does not describe
the current accepted product state.

Documentation-only changes do not require product tests under the current delivery cadence.
Changes to application source, tests, dependencies, migrations, Compose, CI, build scripts,
or verification scripts require the applicable focused checks and full gate before
integration.
