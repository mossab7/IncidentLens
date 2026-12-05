# Lifecycle recovery review

**Decision: APPROVED**
**Exact candidate SHA:** `81be328b383463f3213473a8b3aa5d9938699764`
**Reviewed delta:** `5f2cdbc378907bbe42ce084a9b758514bc0a448d..81be328b383463f3213473a8b3aa5d9938699764`
**Scope:** `scripts/test-grafana-e2e.sh` and `tests/test_grafana_e2e_runner_cleanup.py` only.

## Findings

No blocking findings in the lifecycle recovery scope.

- The runner installs EXIT, SIGINT, and SIGTERM handling before writing the Compose environment or starting services (`scripts/test-grafana-e2e.sh:94-169`). The EXIT handler preserves a primary test failure when teardown also fails, returns teardown/inventory failure when the main run succeeded, and prints the zero-resource confirmation only after successful teardown and all three successful inventory queries (`:94-162`).
- Startup ordering is coherent: PostgreSQL and Grafana are started with Compose health readiness (`:208`); the runner verifies the project-owned network labels and private, non-overlapping subnets, then obtains and validates dynamically published loopback ports (`:209-263`); it bootstraps credentials, builds services, and starts API/frontend/worker with readiness before the PostgreSQL integration check and first Playwright spec (`:265-272`). The API remains up through the first spec and is only stopped for the intended degraded-state journeys afterward (`:273-278`).
- Isolation uses a per-run Compose project name (`:7`), Compose-created project networks checked by exact project/network labels (`:218-246`), and dynamically assigned loopback-only Grafana/PostgreSQL ports (`:250-260`). The fixture defines real PostgreSQL, pinned Grafana, and Prometheus services; the runner invokes real Playwright specs against that stack.
- Failure paths are bounded: startup, build, tests, teardown, log collection, and each resource query run under `timeout`; teardown and inventory failures cannot be reported as success (`:101-145`, `:208-278`). Resource verification includes stopped containers and checks containers, networks, and volumes using the exact Compose project label (`:113-145`).
- Signal handling covers signals during command launch, active execution, completion, and cleanup. The runner publishes/reaps the timeout PID, signals its process group with a PID fallback, waits before invoking Compose teardown, retains the first cleanup signal status, and allows repeated signals during cleanup without restarting teardown (`:19-92`, `:94-166`). Existing cleanup tests cover SIGINT/SIGTERM, launch publication races, command-completion ordering, repeated signals at teardown and each inventory stage, primary-status preservation, query timeouts, and residual resources (`tests/test_grafana_e2e_runner_cleanup.py:318-660`).
- The completion observer fails closed when `ps` cannot provide a usable observation, distinguishes a missing process from an unobservable live PID, and recognizes a zombie as an exited child (`tests/test_grafana_e2e_runner_cleanup.py:183-222`). The completion-race test verifies the timed command exits before signal injection and that cleanup starts afterward (`:508-567`).

`git diff --check` passed for the reviewed delta. No tests or Docker commands were run as instructed; this is a source review, not a verification-gate result.

## Ancestry

The exact reviewed commit is a descendant of both accepted product integration `3547bd206db17c725e1ce1e5de4d2e15c6646be5` and older accepted ancestor `e1b3c46c7553891b8b712502e11c2920feb7d3d0`.

Every inherited rejected or unaccepted SHA named in the review request is an ancestor of this candidate: `b2d14dcc559a1ce929a84d560cbfd7a57754ab3f`, `33bd981ac9b78d0a77d8c5930c383ede0db6b4e8`, `43fa0e6fcef303be740a5e6710b776cd6a72261d`, `feb2493afb8074efe27b028539b063de41411072`, `5f2cdbc378907bbe42ce084a9b758514bc0a448d`, `94c3b54ef656453dfaaefc079d218155cb9ddfdd`, `b2834c3f45dbdaf6fabc207a0822acb54c60efa9`, `43398c3e142c6fe52472b1d847de99c190f9a5d9`, `4711f1d21c5eb07b5b7d620d1077ca5edca2f98b`, `5a2774a39fed859807e8bff0a57c7e1b339cc309`, `80b44787330ade293236fbc28739b7cef6f5b8a9`, `a43191ec243bbc77cb9de94e57f910987b17859e`, `db96f21a054639f143e87b53ea185ce41ae5fed1`, and `00448f32140a33b6b6b2eabf175c683267311e26` (prior tester PASS, unintegrated). This scoped approval does not endorse those inherited candidates.

This approval covers only the parent lifecycle-recovery scope. The final roles candidate still requires a fresh full-diff review from the accepted base and its complete verification gate.
