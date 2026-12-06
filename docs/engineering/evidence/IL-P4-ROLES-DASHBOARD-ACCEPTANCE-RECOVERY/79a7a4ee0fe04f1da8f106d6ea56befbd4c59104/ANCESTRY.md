# Candidate ancestry and review scope

Candidate: `79a7a4ee0fe04f1da8f106d6ea56befbd4c59104`
Direct parent: `631fe57617a4dc42b06d2cd04bb756fc83005a99`
Latest accepted product base: `3547bd206db17c725e1ce1e5de4d2e15c6646be5`
Candidate branch: `recovery/il-p4-roles-dashboard-acceptance-20261205`

## Rejected or unreviewed ancestry

Candidate-only rejected or unreviewed ancestors:

- `43398c3e142c6fe52472b1d847de99c190f9a5d9` — rejected by the independent full-gate tester and reviewer. The recorded full-gate failure was `timeout 1200 ./scripts/verify.sh` exit 1 because `tests/test_run_e2e_cleanup.py` expected five identity fields while the runner emitted seven. The task history records subsequent fixes to the cleanup assertions, role-denied quota handling, Alertmanager credential regression coverage, and live Grafana degraded-state coverage. These fixes are present in the final diff but remain subject to fresh exact-SHA review and full-gate testing.
- `db96f21a054639f143e87b53ea185ce41ae5fed1` — rejected by its independent tester with exit 2 for a production-auth test-fixture mismatch. The task history records fixture recovery child `b16342ac9484e32412d1fb4cf7197dd8548db596`, which received scoped independent tester/reviewer approval and is in this candidate's ancestry. The final role fixture still requires the umbrella full gate.
- `d37ad99d147fad473389cb6e54c4c80d21e02f1b` — superseded intermediate candidate; its focused cleanup test passed 4/4, but no exact-SHA independent full gate or review was recorded.

The Phase 1 SHA `b2d14dcc559a1ce929a84d560cbfd7a57754ab3f` is an ancestor, but it is also an ancestor of accepted base `3547bd206db17c725e1ce1e5de4d2e15c6646be5`; it adds no candidate-only ancestry beyond the accepted baseline.

The following rejected/quarantined SHAs are not ancestors of this candidate: `f481396db5e791dd82dfa074a6481cd9896e307c`, `e3f2c88167699b3ea32f1fe11c40d1faa5a94138`, `244edba5a55263bc9e0a82dfdfdc4795693afbf6`, `fd12e002123b5b8a5f5a63024ccdd8663d919b80`, `b51c54f6d5ff5542d2aaa6dee4090d176fb8d1f7`, `690478792ec63b2d508704430bb44a6a031ee89b`, and `b4a5c078a4a07eae69affcc011a7c88d869d891c`.

Other listed ancestors `5a2774a39fed859807e8bff0a57c7e1b339cc309`, `80b44787330ade293236fbc28739b7cef6f5b8a9`, `a43191ec243bbc77cb9de94e57f910987b17859e`, `00448f32140a33b6b6b2eabf175c683267311e26`, `4711f1d21c5eb07b5b7d620d1077ca5edca2f98b`, and `c3ab51fc3cefa574940754036639d9d823755a3a` are already in accepted base `3547bd2`.

## Final-diff and transfer evidence

`git diff --name-status 3547bd206db17c725e1ce1e5de4d2e15c6646be5 79a7a4ee0fe04f1da8f106d6ea56befbd4c59104` is recorded in `DIFF-INVENTORY.md`. The candidate's Grafana E2E files have the exact same Git blob IDs as the independently tested child `2e7b681c63ec558c52aa9222632a5513dee6af92`; this candidate does not inherit the child's branch or commit. This confirms the scoped tested file contents were carried over, but does not approve the remaining umbrella diff.
