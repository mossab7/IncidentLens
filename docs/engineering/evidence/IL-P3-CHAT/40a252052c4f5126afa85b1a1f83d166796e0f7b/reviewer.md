# Independent review — IL-P3-CHAT

- Reviewer: independent reviewer
- Candidate: `40a252052c4f5126afa85b1a1f83d166796e0f7b`
- Base: `7e6a6539d23ac904934f51031d12618c926bf5fb`
- Reviewed at: `2026-11-30 22:25:05 UTC`
- Verdict: **CHANGES_REQUIRED**

## Findings

### HIGH — Reject provider streams that end without a completion marker

`backend/app/chat.py:199-211` returns early when it sees OpenAI `[DONE]` or Ollama `done: true`, but reaching the end of the HTTP body without either marker is treated as a normal end of iteration. `backend/app/chat_service.py:210-225` then validates the partial accumulated answer and can persist it as `completed`. A transient disconnect or truncated upstream response can therefore be presented and stored as a complete answer. Track the provider terminal marker and raise a normalized provider error when EOF arrives first; cover both provider formats.

### HIGH — Require evidence support for substantive chat conclusions

`backend/app/chat_service.py:225` calls `validate_citations`, which only rejects citations that do not resolve and returns an empty list when the answer has no citations. Thus an answer can assert a finding or cause with no evidence citation and still be committed as `completed` with no evidence IDs, despite the finding contract in `docs/ARCHITECTURE.md` requiring evidence IDs or an explicit insufficient-evidence statement for conclusions. Enforce that contract for chat answers (including the no-loaded-evidence case), with tests for uncited conclusions and explicit insufficient-evidence answers.

## Review notes

- Workspace authorization is applied to investigation lookup, turn lookup, event replay, worker investigation/evidence reads, and composite workspace foreign keys. Idempotency uses a per-workspace advisory lock, a unique scoped key, and a SHA-256 message hash conflict check.
- Worker claiming uses `FOR UPDATE SKIP LOCKED`; generation runs independently of the HTTP subscriber, and event writes precede the terminal status/event commit. The SSE cursor accepts ASCII non-negative decimal IDs, rejects values above signed 32-bit range, and filters replay to the authorized turn/workspace.
- Provider requests reuse the decision provider’s validated DNS pins, disable redirects and environment proxy use, enforce timeouts, and cap streamed response bytes. Context and generated answer are bounded. Evidence/user text is framed as untrusted prompt data and citations are checked against workspace/investigation-loaded evidence IDs.
- Migration composite foreign keys and unique constraints are present. Worker startup gives investigation jobs priority and polls chat jobs when no investigation is claimable.
- UI reconnect works for the in-memory active turn; citations currently link to `#evidence-<id>` anchors that are not rendered in this UI. This is a low-priority usability defect.

## Verification and limits

No tests were run as part of this read-only review. The task handoff reports `timeout 1200 ./scripts/verify.sh` and isolated Compose E2E passing on this exact SHA, plus 27 integration tests, 70 unit tests, and frontend checks. No live external model/provider was exercised. Review was against the exact detached candidate SHA.
