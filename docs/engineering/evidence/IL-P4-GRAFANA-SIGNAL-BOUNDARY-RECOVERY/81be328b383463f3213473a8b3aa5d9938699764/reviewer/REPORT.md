# Independent reviewer report — IL-P4-GRAFANA-SIGNAL-BOUNDARY-RECOVERY

**Status: APPROVED** (scoped code review only)

## Candidate and scope

- Candidate: `81be328b383463f3213473a8b3aa5d9938699764`
- Repair parent: `feb2493afb8074efe27b028539b063de41411072`
- Exact repair delta: only `tests/test_grafana_e2e_runner_cleanup.py`
- Reviewed the bounded `ps -o stat= -p PID` observer, completion-race synchronization, adjacent launch and repeated-signal assertions, CI assumptions, cleanup/status behavior, and ancestry. No candidate files were changed.

## Findings

None in the scoped repair delta.

The observer fails closed when `ps` cannot be started or exceeds its one-second subprocess timeout (`OSError` and `TimeoutExpired` become assertion failures). It rejects unexpected exit statuses, diagnostics or output on the no-match status, multiple states, and an empty state for a PID that still exists. For empty output, `os.kill(pid, 0)` must raise `ProcessLookupError` to confirm ESRCH; `PermissionError` becomes an assertion failure, and other OS errors also propagate as failures. A live PID omitted by `ps` fails. A state beginning with `Z` is accepted as an exited child awaiting reaping; other observed states continue polling until the bounded deadline and then fail. Thus unavailable or ambiguous observations do not satisfy the completion barrier.

The completion-race test records `timeout-completed` only after the observer returns, releases signal injection afterward, and asserts `up-completing < up-exit < timeout-completed < signal-injected < down-start`, one cleanup, and one inventory query per resource kind (`tests/test_grafana_e2e_runner_cleanup.py:508-567`). The launch-boundary assertions remain present (`:460-506`), as do the repeated-signal cleanup cases (`:569` onward); the repair delta does not change those fixtures or assertions.

The selected `ps -o stat= -p PID` form is compatible with the repository CI's `ubuntu-latest` runner, where procps is available (`.github/workflows/verify.yml`). The test suite already depends on a Bash/Linux-style process environment. No test execution was performed, per assignment.

## Ancestry and review boundary

Both accepted product anchors are ancestors of this candidate: `3547bd206db17c725e1ce1e5de4d2e15c6646be5` and older accepted anchor `e1b3c46c7553891b8b712502e11c2920feb7d3d0`. The following inherited candidate SHAs are also ancestors; their presence is recorded for provenance and is not endorsed by this scoped child review:

- `b2d14dcc559a1ce929a84d560cbfd7a57754ab3f`
- `33bd981ac9b78d0a77d8c5930c383ede0db6b4e8`
- `43fa0e6fcef303be740a5e6710b776cd6a72261d`
- `feb2493afb8074efe27b028539b063de41411072`
- `5f2cdbc378907bbe42ce084a9b758514bc0a448d`
- `94c3b54ef656453dfaaefc079d218155cb9ddfdd`
- `b2834c3f45dbdaf6fabc207a0822acb54c60efa9`
- `43398c3e142c6fe52472b1d847de99c190f9a5d9`
- `4711f1d21c5eb07b5b7d620d1077ca5edca2f98b`
- `5a2774a39fed859807e8bff0a57c7e1b339cc309`
- `80b44787330ade293236fbc28739b7cef6f5b8a9`
- `a43191ec243bbc77cb9de94e57f910987b17859e`
- `db96f21a054639f143e87b53ea185ce41ae5fed1`

The separately identified unintegrated ancestor `00448f32140a33b6b6b2eabf175c683267311e26` is present in this history as well and is not endorsed by this child review. The exact repair parent is the sole parent of the reviewed commit. The final parent/roles candidate still requires a fresh full-diff review from accepted product state and its required full gate; this approval does not cover that candidate or inherited history.

## Commands and verification limits

- `git show`, exact parent-to-candidate diff, line inspection, and `git merge-base --is-ancestor` checks: exit 0.
- Tests and quality gates: not run, as instructed.
- Modified file: this reviewer report only.
