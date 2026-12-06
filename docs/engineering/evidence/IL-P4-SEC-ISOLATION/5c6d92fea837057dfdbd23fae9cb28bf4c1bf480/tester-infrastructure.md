# Tester isolation setup

Candidate: `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480`.

- Fresh detached worktree: `/tmp/incidentlens-p4-isolation-test-5c6d92f`.
- Python: 3.11.2; `uv sync --all-groups` completed with exit 0.
- Isolated Compose project: `ilp4-sec-isolation-r1-tester`.
- PostgreSQL published on loopback port 5551; Docker subnet `10.242.20.0/24`.
- E2E Compose project will be `incidentlens-e2e-ci` (`CI=1`), loopback ports 15551/18041/15181, Docker subnet `10.242.21.0/24`.
- A task-scoped Docker wrapper in `/tmp/incidentlens-p4-isolation-test-docker/bin` attaches these networks to repo Compose commands. It dispatches only `docker compose --profile e2e` commands to the E2E override. It calls `/usr/bin/docker` otherwise and changes no host Docker settings.
- Both subnets were absent from `docker network inspect` at preflight; ports 5551, 15551, 18041, and 15181 were free at preflight.
