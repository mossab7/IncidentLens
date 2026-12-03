# Known issues and environment limitations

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

`docker compose -p il-p4-ui-knowledge-focused run --rm --no-deps frontend pnpm lint` could not create Compose's default bridge network because the Docker daemon's predefined address pools are fully subnetted. The equivalent pinned Node image command (`docker run --rm --network none ... pnpm lint/test/build`) passes without creating a network. Real browser E2E runs use an explicitly created isolated bridge subnet.
