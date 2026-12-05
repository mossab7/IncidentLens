# Docker recovery revalidation

Snapshot: 2026-12-05 12:24 UTC. This supplements the already completed `IL-INFRA-DOCKER-POOL-RECOVERY-20261204` record; its repair and infrastructure attempt counters remain unchanged at 0/3 and 1/3.

## Reconciled host state

- `timeout 20s docker info --format 'Driver={{.Driver}} Root={{.DockerRootDir}} DefaultAddressPools={{json .DefaultAddressPools}}'` — exit 0. Docker uses `overlay2`; `.DefaultAddressPools` is unset (`null`). No daemon configuration was readable at `/etc/docker/daemon.json`; no privileged command or daemon restart was needed.
- `timeout 20s docker network ls ...` — exit 0. Six networks were present: built-in `bridge` (`172.17.0.0/16`), unrelated `miniexchange-e2e_default` (`172.18.0.0/16`), unrelated `42-team-finder_default` (`172.19.0.0/16`), unrelated `teamfinder-review_default` (`172.20.0.0/16`), and built-in `host`/`none` (three built-in networks total). No IncidentLens project network was present before the probe.
- `ip route` — exit 0. Host LAN is `10.30.0.0/16`; Docker routes present before the probe were `172.17.0.0/16` through `172.20.0.0/16`; no overlap was observed.
- `df -h / /tmp` — exit 0, 27 GiB available. `free -h` — exit 0, 3.8 GiB available memory.
- The four database containers identified in the prior checkpoint were all exited. Compose labels tied them to `incidentlens-p1-integration`, `incidentlens-p1-r2`, `incidentlens-p1-r3`, and `incidentlens`; each had a named PostgreSQL volume. The three P1 worktree paths were absent, so those three stopped containers were removed by exact ID without `-v`. Their named volumes were inspected afterward and still exist. The root `incidentlens-db-1` container and its named volume were preserved because its labeled working directory is the dirty shared checkout.

## Isolated network and stack proof

- A disposable Compose project `il-network-probe-20261205` used cached `alpine:3.21`, no ports, and no volumes. `docker compose up -d --wait --wait-timeout 20` exited 0; its container became healthy on the newly allocated `172.21.0.0/16` network. Bounded `docker compose down --remove-orphans` exited 0; post-cleanup queries found zero project containers and networks. The temporary Compose file was removed.
- On the preserved Grafana recovery worktree at candidate source SHA `2e7b681c63ec558c52aa9222632a5513dee6af92`, `timeout --signal=TERM --kill-after=30s 900s ./scripts/test-grafana-e2e.sh` exited 0. The real Compose stack built and started PostgreSQL, Grafana, Prometheus, API, worker, frontend, and Playwright; 7 PostgreSQL role-authorization tests passed, Grafana discovery passed 1/1, Grafana state coverage passed 1/1, and outage coverage passed 2/2. The script reported no remaining project containers, networks, or volumes. It used a unique Compose project name and dynamically allocated loopback ports. The script does not retain a raw run log; these counts and cleanup status were observed directly in its stdout.
- Node/pnpm validation used cached `node:22-bookworm-slim`, exact frontend `packageManager` pin `pnpm@9.15.4`, frozen lockfile installation, and `pnpm run test`; Node `22.23.5`, pnpm `9.15.4`, and the command exited 0. The container ran as the host UID/GID, and no root-owned files were found under `frontend/` in the task worktree.

## Conclusion and limits

The network-capacity blocker is cleared in the current environment: Docker allocated `172.21.0.0/16` to an isolated default Compose project, and the actual IncidentLens Grafana acceptance stack started and cleaned up successfully. The historical reason the network inventory fell from the earlier checkpoint's 46 networks to the current five is not established here; the existing task record documents prior cleanup of 34 verified empty IncidentLens networks. No unrelated networks, containers, images, or persistent database volumes were removed. The previous full-gate exit 0 on accepted SHA `3547bd206db17c725e1ce1e5de4d2e15c6646be5` remains the latest accepted full-gate evidence; this revalidation is not a full project gate and does not approve any product candidate.
