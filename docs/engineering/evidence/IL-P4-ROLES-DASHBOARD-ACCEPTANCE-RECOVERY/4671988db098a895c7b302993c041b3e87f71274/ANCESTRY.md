# Candidate ancestry and acceptance state

- Candidate: `4671988db098a895c7b302993c041b3e87f71274`
- Parent: `6d232cde0452beae2e90b273bdc61e7dab578550` (failed full gate and reviewer CHANGES_REQUIRED; preserved unmerged)
- Accepted comparison base: `3547bd206db17c725e1ce1e5de4d2e15c6646be5`
- Integration branch: `feat/phase2-planning`, checkpoint `6e059e7f8269c773f51047651b620849d8bd8798`.

Candidate-only ancestry since the accepted base: `43398c3e142c6fe52472b1d847de99c190f9a5d9`, `d37ad99d147fad473389cb6e54c4c80d21e02f1b`, `1dd938b977e296c88ee78661409e77a0a5155aa2`, `db96f21a054639f143e87b53ea185ce41ae5fed1`, `b16342ac9484e32412d1fb4cf7197dd8548db596`, `631fe57617a4dc42b06d2cd04bb756fc83005a99`, rejected umbrella `79a7a4ee0fe04f1da8f106d6ea56befbd4c59104`, rejected repair `512e1b3787f098f094426024a7eac1e76e939e5f`, failed candidate `6d232cde0452beae2e90b273bdc61e7dab578550`, and current candidate `4671988db098a895c7b302993c041b3e87f71274`.

This ancestry includes rejected/superseded intermediates `43398c3`, `d37ad99`, `db96f21`, `79a7a4e`, `512e1b3`, and `6d232cde`, plus unapproved `1dd938b`. Ancestry alone is not an integration blocker under the user's policy. The full final diff requires exact-SHA review confirming all inherited findings are resolved.

`4711f1d21c5eb07b5b7d620d1077ca5edca2f98b` and `c3ab51fc3cefa574940754036639d9d823755a3a` are ancestors through accepted base. Previously checked candidates `f481396db5e791dd82dfa074a6481cd9896e307c`, `e3f2c88167699b3ea32f1fe11c40d1faa5a94138`, `244edba5a55263bc9e0a82dfdfdc4795693afbf6`, `b4a5c078a4a07eae69affcc011a7c88d869d891c`, `690478792ec63b2d508704430bb44a6a031ee89b`, `b51c54f6d5ff5542d2aaa6dee4090d176fb8d1f7`, and `458bb0a1a48588e5280dfc0562101c3275666daf` are not ancestors, according to prior direct checks and reports.

## Acceptance state

- `bash -n scripts/test-grafana-e2e.sh`: exit 0.
- `PYTHONPATH=backend uv run ruff check tests/test_grafana.py`: exit 0.
- `PYTHONPATH=backend uv run ruff format --check tests/test_grafana.py`: exit 0.
- `PYTHONPATH=backend uv run pytest tests/test_grafana.py -q`: exit 0, 9 passed in 0.69s.
- `git diff --check`: exit 0.
- `timeout --signal=TERM --kill-after=10s 900s ./scripts/test-grafana-e2e.sh`: exit 0 from 2026-12-05T13:44:05Z to 13:45:26Z. The role authorization suite passed 7 tests with API/frontend active and worker delayed; the worker then started for real Grafana browser tests (1 + 1 + 2 passed). The fixture uses the production dashboard provider file and dynamic workspace allowlist.
- Project `incidentlens-grafana-65218-22444` left no matching containers, networks or volumes after cleanup.
- Fresh exact-SHA full gate and full-diff review are pending; no integration approval exists.
