# Independent tester result — IL-P4-GRAFANA-HEALTHY-FRAME-DATA

**Status: PASS for the scoped recovery task.** This result does not accept the inherited roles/dashboard candidate or replace its full integration gate.

- Candidate SHA: `2e7b681c63ec558c52aa9222632a5513dee6af92`
- Narrow-delta base: `54804287f5b7a673eb4a5bd8b0d0d9343690d2cb`
- Fresh detached worktree: `/tmp/incidentlens-grafana-data-tester-2e7b681`
- Candidate delta: one added assertion in `frontend/e2e/grafana.spec.ts`; `git diff --check` passed.
- Test window: 2026-12-05 UTC.

## Results

The pinned toolchain check passed with Node `v22.23.5` and pnpm `9.15.4`. Frozen-lockfile installation completed and `pnpm run test` (TypeScript project check) exited 0.

The real isolated Grafana/Prometheus Compose fixture exited 0. It passed 7 PostgreSQL role authorization tests, the live Grafana discovery spec (1), live no-data/stale-state spec (1), and both outage specs (2). The healthy datasource response was served by the live Grafana/Prometheus fixture; the existing Playwright test rejects a `data.values` array whose length is zero. No HTTP response mock replaces this fixture. The runner confirmed that no containers, networks, or volumes remained for its unique Compose project.

## Exact commands and evidence

| UTC start–end | Command | Exit | Evidence |
| --- | --- | ---: | --- |
| 2026-12-05 12:22:28–12:22:43 | `timeout --signal=TERM --kill-after=20s 600s docker run --rm --user 1000:1000 -e HOME=/tmp -e COREPACK_HOME=/tmp/corepack -e PNPM_HOME=/tmp/pnpm -e PNPM_STORE_DIR=/tmp/pnpm-store -v /tmp/incidentlens-grafana-data-tester-2e7b681/frontend:/workspace -w /workspace node:22-bookworm-slim sh -lc 'node --version && corepack pnpm --version && corepack pnpm install --frozen-lockfile && corepack pnpm run test'` | 0 | `node22-pnpm.log`, `node22-pnpm.meta` |
| 2026-12-05 12:22:52–12:24:16 | `timeout --signal=TERM --kill-after=30s 900s ./scripts/test-grafana-e2e.sh` | 0 | `grafana-e2e.log`, `grafana-e2e.meta` |
| 2026-12-05 12:23:13 | `git diff --check 54804287f5b7a673eb4a5bd8b0d0d9343690d2cb 2e7b681c63ec558c52aa9222632a5513dee6af92` | 0 | `diff-ancestry.log` |

The frontend command checks the application TypeScript project; the changed E2E assertion itself was executed by the real Playwright Grafana discovery spec.

## Ancestry

`54804287f5b7a673eb4a5bd8b0d0d9343690d2cb` is the direct parent of this candidate, and the candidate adds only the one-line assertion above. The inherited `ANCESTRY.md` reports these rejected or unaccepted ancestors: `b2d14dcc559a1ce929a84d560cbfd7a57754ab3f`, `33bd981ac9b78d0a77d8c5930c383ede0db6b4e8`, `43fa0e6fcef303be740a5e6710b776cd6a72261d`, `feb2493afb8074efe27b028539b063de41411072`, `5f2cdbc378907bbe42ce084a9b758514bc0a448d`, `94c3b54ef656453dfaaefc079d218155cb9ddfdd`, `b2834c3f45dbdaf6fabc207a0822acb54c60efa9`, `43398c3e142c6fe52472b1d847de99c190f9a5d9`, `4711f1d21c5eb07b5b7d620d1077ca5edca2f98b`, `5a2774a39fed859807e8bff0a57c7e1b339cc309`, `80b44787330ade293236fbc28739b7cef6f5b8a9`, `a43191ec243bbc77cb9de94e57f910987b17859e`, `db96f21a054639f143e87b53ea185ce41ae5fed1`, and `00448f32140a33b6b6b2eabf175c683267311e26`.

The quarantined `f481396db5e791dd82dfa074a6481cd9896e307c`, `e3f2c88167699b3ea32f1fe11c40d1faa5a94138`, and `244edba5a55263bc9e0a82dfdfdc4795693afbf6` are not ancestors. This scoped PASS covers only the new assertion and its required checks. Review the full final diff against the accepted product base before any umbrella integration; inherited history is not approval.
