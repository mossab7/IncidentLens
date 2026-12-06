# Known issues and environment limitations

The dated entries below are historical environment observations, not assertions about the
current host. Later isolated Compose verification passed on product SHA
7ad316b907a04276f1c9c7833fe7501565ce36c4; the exact result is documented in
RELEASE_STATUS.md. The demo and Grafana runners use unique Compose projects and
Compose-assigned project networks. The 2026-12-03 address-pool failure did not reproduce in
that accepted full gate.

## 2026-11-29: Node.js and pnpm are unavailable

The host does not have Node/pnpm. The pinned frontend commands are run in the Node 22 Compose image during `scripts/verify.sh`; host availability is not required for that gate.

## 2026-11-29: common development ports are occupied

Host ports 5432, 3000, 3001, and 80 are occupied by pre-existing processes. Compose will
use alternate configurable host ports while services communicate over the internal network.

## Verification environment limitations

- 2026-11-29: `INCIDENTLENS_DB_PORT=5434 ./scripts/verify.sh` reached the frontend gate after all Python and real-Postgres checks passed, but the host does not contain Corepack (`corepack: command not found`). The equivalent frontend lint/test/build passed in the pinned Node 22 Compose image. CI provisions Node 22 and enables Corepack before invoking this same script.

## Frontend test script argument

The contributor-guide example `pnpm --dir frontend test --run` does not match the current frontend package script. The package's `test` script is `tsc -b --pretty false`, so pnpm rejects `--run` as an unknown option. Use `pnpm --dir frontend test` for the configured TypeScript check; browser behavior is covered by the Playwright E2E suite through Compose. The invalid `--run` invocation was not counted as a passing test.

## 2026-12-03: Compose frontend command hit Docker subnet exhaustion

At that time, `docker compose -p il-p4-ui-knowledge-focused run --rm --no-deps frontend pnpm lint` could not create a default network because the daemon address pools were exhausted. The frontend checks also ran in the pinned Node image without network access. Later accepted browser/demo runners use unique Compose project names and Compose-assigned project networks; they do not create custom subnets. That isolated setup passed the full gate on the accepted product snapshot listed above.
