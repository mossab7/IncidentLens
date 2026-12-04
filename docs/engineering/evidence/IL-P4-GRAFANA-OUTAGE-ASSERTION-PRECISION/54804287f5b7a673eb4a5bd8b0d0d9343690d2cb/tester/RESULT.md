# Independent tester result

**Status: BLOCKED for the complete prescribed command set; PASS for all candidate acceptance criteria exercised by the real Grafana/Prometheus E2E fixture.**

- Candidate: `54804287f5b7a673eb4a5bd8b0d0d9343690d2cb`
- Base: `81be328b383463f3213473a8b3aa5d9938699764`
- Detached worktree: `/tmp/incidentlens-p4-grafana-outage-tester-5480428`
- Test window: 2026-12-04 21:43:30–21:46:39 UTC
- Reviewed final delta: `frontend/e2e/grafana-outage.spec.ts`, `frontend/e2e/grafana.spec.ts` only.

## Results

The real Grafana/Prometheus fixture passed all acceptance assertions. The healthy datasource query returned HTTP 200 and the spec verified `results.A`, no error, at least one frame, each `schema.refId === "A"`, nonempty schema fields, and array-valued `data.values`. The outage test stopped Prometheus and sent a real HTTP datasource query to Grafana; it verified HTTP 400 and the nested `results.A` downstream 502 with a nonempty string error. The outage error predicate requires the exact `http://prometheus:9090/api/v1/query` URL at a URL boundary and concrete network failure evidence. The negative cases for malformed object/array errors, missing errors, wrong refId, wrong port, lookalike host, missing path boundary, unrelated nested text, and generic `connect` all passed. The specs also assert the test credential is absent from the response. No HTTP response mock is used.

The required host frontend command could not start because `pnpm` is not installed (`127`). No retry was made. The real Compose fixture did run the candidate E2E specs successfully, including both outage-contract tests.

## Commands and evidence

| UTC start–end | Exact command | Exit | Log |
| --- | --- | ---: | --- |
| 2026-12-04 21:44:33–21:44:33 | `pnpm --dir frontend run test` | 127 | `frontend-test.log` |
| 2026-12-04 21:44:47–21:45:55 | `timeout --signal=TERM --kill-after=30s 900s ./scripts/test-grafana-e2e.sh` | 0 | `grafana-e2e.log` |
| 2026-12-04 21:46:39–21:46:39 | `git diff --check 81be328b383463f3213473a8b3aa5d9938699764 54804287f5b7a673eb4a5bd8b0d0d9343690d2cb` | 0 | `diff-check.log` |

The fixture output records the real Grafana and Prometheus containers starting, the Prometheus outage scenario, both outage tests passing (`2 passed`), and the other Grafana specs passing. It ends with confirmation that no project containers, networks, or volumes remain. Credentials were not present in persisted test logs.

The canonical ancestry report was external to this detached checkout and was read at `/tmp/incidentlens-phase2/docs/engineering/evidence/IL-P4-GRAFANA-OUTAGE-ASSERTION-PRECISION/54804287f5b7a673eb4a5bd8b0d0d9343690d2cb/ANCESTRY.md`. It identifies inherited rejected/unaccepted commits through the base; that ancestry does not endorse those commits. This assessment covers only the candidate's two-file delta.

Only tester evidence files were added in this worktree; no source files were edited.
