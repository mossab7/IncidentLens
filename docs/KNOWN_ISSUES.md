# Known issues and environment limitations

## 2026-11-29: Node.js and pnpm are unavailable

`node` and `pnpm` are not installed in the supplied environment. Frontend installation,
linting, tests, and builds are therefore currently **unverified**. Install the versions
pinned in `.node-version`/`package.json`, then run the frontend commands in `AGENTS.md`.

## 2026-11-29: ripgrep is unavailable

`rg` is not installed. Repository searches use `find`/`grep` as a temporary fallback.
This does not affect runtime behavior.

## 2026-11-29: common development ports are occupied

Host ports 5432, 3000, 3001, and 80 are occupied by pre-existing processes. Compose will
use alternate configurable host ports while services communicate over the internal network.

## Verification environment limitations

- 2026-11-29: `INCIDENTLENS_DB_PORT=5434 ./scripts/verify.sh` reached the frontend gate after all Python and real-Postgres checks passed, but the host does not contain Corepack (`corepack: command not found`). The equivalent frontend lint/test/build passed in the pinned Node 22 Compose image. CI provisions Node 22 and enables Corepack before invoking this same script.
