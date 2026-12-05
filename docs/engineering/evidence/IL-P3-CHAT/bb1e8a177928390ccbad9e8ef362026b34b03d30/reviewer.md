# IL-P3-CHAT independent review

- Verdict: **REJECTED** (`CHANGES_REQUIRED`)
- Role: independent reviewer
- Candidate: `bb1e8a177928390ccbad9e8ef362026b34b03d30`
- Clean base: `5f43349025c15322dd67ec523314412c07c2665b`
- Review worktree: `/tmp/incidentlens-p3-chat-review-bb1e8a1` (detached at candidate)
- Reviewed at: `2026-11-30 22:37:33 UTC`
- Rejected candidate ancestry check: `git merge-base --is-ancestor 40a252052c4f5126afa85b1a1f83d166796e0f7b bb1e8a177928390ccbad9e8ef362026b34b03d30` returned exit 1; rejected candidate is not an ancestor.
- Scope: diff from the stated clean base; provider parsing, service/worker lifecycle, API authorization and replay, schema/migration, frontend rendering, tests, prompt/data handling, and provider transport.
- Verification: `git diff --check` passed. No tests were run during this read-only review. Implementer-reported checks (9 unit, 27 PostgreSQL integration, frontend, 2 E2E) were not independently reproduced here. Live external provider behavior remains untested per task brief.

## Findings

### HIGH — Unvalidated answer text is streamed and durably exposed before citation validation

`backend/app/chat_service.py:236-251` appends each provider delta to `answer` and commits it as a `delta` event before `validate_citations(answer, allowed_ids)` runs after the stream ends. A provider can therefore emit a substantive unsupported claim, which is available to the SSE subscriber and remains in event replay, then fail terminally with `invalid_citation`. Clearing `assistant_text` and emitting a later failed event does not retract the already delivered/stored deltas. The existing invalid-citation test checks only the final failure code and misses that the ungrounded claim was already emitted.

This violates the acceptance requirement that substantive answers require a valid evidence citation or an explicit insufficiency statement. Validate the content before making it visible (for example, stage deltas privately and publish only after validation, or implement a sound incremental scheme that cannot expose an unvalidated substantive prefix), and add an HTTP replay regression proving an invalid-citation answer is never emitted as a delta.

### MEDIUM — A worker crash leaves turns permanently `running`

`backend/app/chat_service.py:161-174` commits `status="running"` before doing generation. The claim query at lines 162-166 only selects `queued` rows, and no lease, heartbeat, or stale-running recovery exists. A worker/container restart after the claim strands the turn indefinitely, occupies workspace active capacity, and makes the idempotent retry return that same non-progressing turn. Add a recoverable claim lease/attempt model or a safe stale-turn recovery policy and test worker restart during generation.

## Positive review notes

- Chat turn and event queries bind workspace and investigation; composite foreign keys preserve workspace ownership.
- Event reconnect uses an authenticated turn lookup and filters by the authenticated workspace plus turn and cursor. Cursor validation rejects non-decimal/negative/oversized values.
- Evidence detail lookup binds evidence ID, investigation ID, and workspace ID; frontend citation anchors resolve to that authenticated endpoint and render JSON as escaped text.
- OpenAI-compatible `[DONE]` and Ollama `done: true` are required; Ollama terminal packets yield their final content before completion. Provider EOF without a terminal marker fails as truncated. Response bytes and total generation duration are bounded.
- The configured responder reuses the DNS-pinned transport, disables redirects/environment proxy use, and keeps prompt/evidence content within the existing decision context bound. No model tool interface or user-selected network target was introduced.
- Migration includes workspace-bound composite foreign keys and idempotency uniqueness. Worker claims use `FOR UPDATE SKIP LOCKED`; request idempotency uses a workspace transaction advisory lock and body hash.

## Review conclusion

The high-severity citation exposure defect blocks approval. The running-turn crash recovery gap should also be corrected before relying on durable chat turns. Re-review the new exact candidate after repair and independent tests.
