# Independent review: 04800748a100f740b9f1237a12c7abeef0c8d286

**Decision: APPROVED.** No blocking findings in the reviewed documentation and evidence diff.

- Candidate: `04800748a100f740b9f1237a12c7abeef0c8d286` (detached worktree; HEAD matched this SHA).
- Accepted base: `7ad316b907a04276f1c9c7833fe7501565ce36c4` (ancestor of candidate).
- Review time: `2026-12-05 23:15 UTC`.
- Scope: full base-to-candidate diff, source cross-checks for documentation claims, evidence presence/redaction review, and commit ancestry. Candidate diff contains only 15 README/docs/evidence paths, listed below.
- Limits: read-only review apart from this report. I did not run tests, product gates, Docker workflows, a clean-clone setup, or external-provider checks. Historical run results below are checked against the copied reports and logs, not rerun by this reviewer. The targeted credential-pattern scan is not an exhaustive secret audit.

## Acceptance checks

- `README.md`, `docs/DEPLOYMENT.md`, `docs/RELEASE_STATUS.md`, `docs/TROUBLESHOOTING.md`, and `docs/engineering/QUALITY_GATES.md` describe the deterministic local provider, real local API/PostgreSQL/Prometheus/Loki/demo flows, and unverified external providers separately. They explicitly state clean-clone acceptance is pending and the product is not production-ready. The documented production identity, credential-delivery, operational, backup, and topology limits are consistent with `docs/SECURITY.md` and the checked-in Compose/configuration.
- Setup, environment, CORS, migration, reset, evaluation, and verification commands were checked against `scripts/demo.sh`, `scripts/verify.sh`, `compose.yaml`, demo overlays, `backend/app/config.py`, `backend/app/providers/decision.py`, and the referenced evaluation reports. No source mismatch requiring a documentation change was found.
- The three findings from rejected intermediate `1f87e0fb7a3888c124be9d3ec50f2df842c3eb6a` are fixed in this final diff:
  1. Exact-7ad full-gate and reviewer evidence now resolves under the full-SHA evidence directory. `RELEASE_STATUS.md:49-67` and `QUALITY_GATES.md:18-37` link the report, stage summary, redacted log, and exact-SHA reviewer report. The copied gate report and metadata state SHA `7ad316b907a04276f1c9c7833fe7501565ce36c4` before/after and exit 0; stage counts agree across the report and log.
  2. `TROUBLESHOOTING.md:94-100` states `DECISION_API_KEY` is optional, only used on the OpenAI-compatible path, and not sent by the Ollama path. This matches the empty default and conditional header in `backend/app/config.py` and `backend/app/providers/decision.py`.
  3. `TROUBLESHOOTING.md:53-60` distinguishes successful boot-failure cleanup (generated state and pointer removed), failed cleanup (project marker/log retained), and abrupt termination. This matches `scripts/demo.sh:130-150`.
- I inspected all nine files in the copied exact-7ad evidence directory. A targeted scan found no private-key headers, common provider tokens, long bearer credentials, database URI credentials, or URI userinfo. The copied gate log has an empty `TEST_DATABASE_URL=` line and no database URL value. `sanitization.txt` records that the raw log containing a disposable database URL was not copied.

## Ancestry

- `1f87e0fb7a3888c124be9d3ec50f2df842c3eb6a` is the candidate's direct parent. Its three findings listed above are repaired by `0480074`.
- The six rejected historical commits listed by the accepted-7ad reviewer report are ancestors only through previously accepted product history at `5361802c207ca6e07911b546c782aced4f92ac0f`: `4711f1d21c5eb07b5b7d620d1077ca5edca2f98b`, `5a2774a39fed859807e8bff0a57c7e1b339cc309`, `80b44787330ade293236fbc28739b7cef6f5b8a9`, `a43191ec243bbc77cb9de94e57f910987b17859e`, `b2d14dcc559a1ce929a84d560cbfd7a57754ab3`, and `c3ab51fc3cefa574940754036639d9d823755a3a`. Each is an ancestor of `5361802`; the accepted-7ad reviewer report records these as inherited historical ancestry and describes the corrected product tree as approved. No new rejected ancestry is introduced beyond the repaired `1f87e0f` docs iteration.
- Rejected candidates `d495607` and `8c32338` are not ancestors of this candidate.

## Changed paths

`README.md`; `docs/DEPLOYMENT.md`; `docs/KNOWN_ISSUES.md`; `docs/RELEASE_STATUS.md`; `docs/TROUBLESHOOTING.md`; `docs/engineering/QUALITY_GATES.md`; and these evidence files under `docs/engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/`: `focused-grafana-diagnostic/RESULT.md`, `post-integration-attempt-1/report.md`, `post-integration-attempt-2/RESULT.md`, `post-integration-attempt-2/run-metadata.txt`, `post-integration-attempt-2/sanitization.txt`, `post-integration-attempt-2/stage-results.md`, `post-integration-attempt-2/verify-redacted.log`, `publication/RESULT.md`, and `reviewer/REPORT.md`.
