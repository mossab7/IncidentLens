# Independent review: IL-P4-SEC-ISOLATION

- Candidate: `b4a5c078a4a07eae69affcc011a7c88d869d891c`
- Exact base: `fa7a60e58ab2d61e88678913ce34989126dcbe24`
- Candidate parent: `fa7a60e58ab2d61e88678913ce34989126dcbe24` (matches requested base)
- Result: **CHANGES_REQUIRED**

## Finding

**MEDIUM — HTTP isolation acceptance is not fully regression-tested.**

`tests/integration/test_workspace_isolation.py::test_foreign_workspace_ids_are_hidden_across_http_resources` checks cross-workspace IDs for incident, investigation, incident dashboard discovery, chat turn creation, chat event access, and direct evidence retrieval. It also checks that knowledge search does not return the other workspace's document. It does not exercise an actual investigation SSE response/stream or assert stream event contents; it does not fetch a chat event containing citations and verify citation bodies/IDs are hidden; it does not exercise Alertmanager webhook token-to-workspace mapping against payload workspace-like fields; and it does not send workspace-selection headers or fields to prove they are ignored/rejected. These are explicit parts of the child acceptance criteria, so a later regression in these paths could pass the current suite.

Please add real PostgreSQL HTTP cases that: (1) create private investigation events and consume the foreign-workspace SSE route, asserting 404 and no private event data; (2) create a chat event with a citation/evidence reference and request it from the other workspace, asserting no citation data; (3) send an alert with workspace-like payload fields under a token mapped to one workspace and prove the alert is only created there; and (4) attempt workspace selection through representative body fields and headers and prove the authenticated token remains authoritative.

## Constraint and migration audit

The model declares `uq_incident_id_workspace`, and each of `investigations`, `alert_receipts`, and `incident_events` has a named composite `(incident_id, workspace_id) -> incidents(id, workspace_id) ON DELETE CASCADE` constraint. Migration `0007_incident_workspace_integrity` creates the referenced unique constraint before replacing the three old single-column FKs. Downgrade restores the old FKs before dropping the unique constraint. The migration lifecycle test upgrades from the initial schema, inserts valid legacy receipt data, upgrades to head, downgrades to base, and re-upgrades; it also exercises valid inserts under the new constraints. The new worker test correctly replaces a test of worker-side detection with a direct assertion that PostgreSQL refuses to persist an invalid cross-workspace investigation, which proves the stronger invariant.

The migration will fail transactionally if legacy data contains mismatched tenant references; it does not rewrite or silently discard such rows. Existing valid rows retain their IDs and relationships. Constraint names match the migration's expected PostgreSQL default names and the ORM declarations.

## Verification

- Exact parent and commit diff inspected; candidate changes only the migration, model, and three tests named in the diff summary.
- `git diff --check BASE CANDIDATE`: passed.
- `uv run ruff check backend tests`: passed.
- `uv run ruff format --check backend tests`: passed.
- `uv run mypy backend`: passed.
- Focused pytest command for workspace isolation, migration lifecycle, and worker tests was attempted from the exact-SHA worktree, but all 11 tests errored at fixture setup because `TEST_DATABASE_URL` is not configured. The first attempt without `PYTHONPATH=backend` also could not import `app`; rerun with the repository's backend path confirmed the missing database configuration.

No implementation or test sources were changed during this review.
