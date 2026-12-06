# Independent review: IL-P3-CHAT-CANCEL-RACE

- Candidate SHA: `76732da3598e4394edae0bf5abac0df7c5115f1a`
- Exact base/parent: `d4d5de08001e0ced790a098f440eddc8a2f329a7`
- Rejected `cd381f01ab978cb56a4db58cf30e77254871b294` ancestry check: false (candidate does not contain the rejected commit)
- Result: **CHANGES_REQUIRED**

## Finding

**MEDIUM — the cancellation retry can become an unbounded detached task.**

At `backend/app/chat_service.py:376-390`, cancellation during `_finalize_chat_turn()` is caught and a second finalization coroutine is passed directly to `asyncio.shield()`. `shield()` schedules that coroutine as a task. If the worker receives another cancellation while awaiting the shield, the new `CancelledError` escapes this handler while the shielded finalizer continues without a retained task handle or deadline. It can continue indefinitely if the database operation hangs, and the claimed turn may remain `running` until lease reclamation. This does not meet the task requirement to avoid unbounded background work.

Please retain explicit ownership of the retry operation, bound its execution, and handle repeated cancellation without leaving a detached task. Add a deterministic PostgreSQL test that cancels during the first terminal commit, cancels again while the fenced retry is blocked, and verifies bounded completion/cleanup, exactly one terminal event, no assistant output or evidence IDs, and no overwrite if a newer claim has replaced the token.

## Reviewed areas

- Outer cancellation handling now spans claim/session exit, context loading, and responder generation.
- Cancellation before any claim is re-raised; the added test checks queued rows and tokens are unchanged.
- Setup-session-exit and final-commit tests use explicit `asyncio.Event` barriers, not sleeps.
- `_finalize_chat_turn()` updates only the matching turn/workspace, `running` status, and claim token, preserving the main stale-worker fence.
- The final-commit test confirms the ordinary single-cancellation path rolls back the first attempt and emits one `failed/cancelled` event without answer text or evidence IDs.
- Existing stale-claim fencing regressions remain present. No unrelated provider error text change or weakened assertion was found.

No tests were run during this read-only review. The implementer-reported tests are not substituted for independent tester evidence.
