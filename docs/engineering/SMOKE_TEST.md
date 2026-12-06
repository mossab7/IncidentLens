# Native delegation smoke evidence

The supervisor used the disposable worktree `/tmp/incidentlens-agent-smoke` on branch
`chore/agent-smoke`, based on infrastructure commit `7cd8e85`. None of these commits were
integrated into the IncidentLens branch.

| Stage | Task | Candidate | Result | Evidence |
| --- | --- | --- | --- | --- |
| Architecture | SMOKE-ARCH-001 | N/A | PASS | Read-only planning report correctly found Phase 1 unmergeable. |
| Implement | SMOKE-IMPL-001 | `afb671585006059507ff94ab6eca5446741c5f38` | PASS | Added only `docs/engineering/plans/smoke-marker.md`; `git diff --check` exited 0; no merge. |
| Test | SMOKE-TEST-001 | `afb671585006059507ff94ab6eca5446741c5f38` | PASS | Found the deliberate `defect: intentional` marker and reported failure accurately. |
| Review | SMOKE-REVIEW-001 | `afb671585006059507ff94ab6eca5446741c5f38` | CHANGES_REQUIRED | Reported the marker as a medium-severity actionable finding; no files changed. |
| Repair | SMOKE-FIX-001 | `7e208284f2e9fd7785d7c51c2d223a5db9c76531` | PASS | Removed only the defect marker; `git diff --check` exited 0; no merge. |
| Re-test | SMOKE-TEST-003 | `7e208284f2e9fd7785d7c51c2d223a5db9c76531` | PASS | Exact candidate SHA, marker existence, heading, absence check, and `git diff --check` all exited 0. |
| Re-review | SMOKE-REVIEW-002 | `7e208284f2e9fd7785d7c51c2d223a5db9c76531` | APPROVED | Confirmed deliberate removal, marker contract, `verify-agent-setup.sh`, and diff cleanliness. |

The first re-test report (`SMOKE-TEST-002`) used an incorrect path. The supervisor rejected it
as stale/mis-scoped rather than treating its failure as a candidate defect, then issued
SMOKE-TEST-003 with the exact path and SHA above.

Technically enforced isolation was the separate Git worktree/branch and candidate SHA checks.
Read-only/no-merge behavior was an assignment policy verified from each role's report; native
delegation does not itself prove a universal write prohibition for every future task.
