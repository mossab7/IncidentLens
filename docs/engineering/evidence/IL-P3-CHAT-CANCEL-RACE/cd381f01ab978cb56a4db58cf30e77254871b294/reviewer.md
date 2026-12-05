# Independent review: IL-P3-CHAT-CANCEL-RACE

- Candidate SHA: cd381f01ab978cb56a4db58cf30e77254871b294
- Exact base: 91f70cdedad0c3934a8e74024dc561ae80a1291c
- Candidate parent: 91f70cdedad0c3934a8e74024dc561ae80a1291c
- Result: CHANGES_REQUIRED

## Finding

**MEDIUM — cancellation during terminal persistence remains uncaught.**

process_chat_one() wraps the claim, setup/context loading, and responder work in a try/except asyncio.CancelledError, then performs the conditional turn update and terminal ChatEvent insert after that handler, in the finalization block (backend/app/chat_service.py, immediately after the if turn_id is None guard). A shutdown or task cancellation delivered while that finalization transaction is awaiting session.execute() or session.commit() propagates out of the worker. If PostgreSQL rolls back the transaction, the durably claimed turn remains running until lease reclamation. This leaves an uncovered post-claim cancellation boundary despite the task criterion that cancellation after the durable claim is persisted terminally.

Please make finalization cancellation-safe (for example, ensure the fenced turn/event transaction completes under a bounded shield or perform an idempotent fenced retry after cancellation) and add a deterministic PostgreSQL barrier test that cancels while terminal persistence is in progress. Assert one terminal failed event, no assistant text/evidence IDs, and that an expired/newer claim cannot be overwritten.

## Reviewed areas

- The new outer cancellation handler correctly covers session exit after claim commit, setup/context loading, and responder generation.
- The deterministic setup-exit test uses asyncio.Event barriers rather than timing sleeps and asserts failed/cancelled, no answer/citations, and one failed event.
- The pre-claim test confirms cancellation before session entry leaves queued rows, generation counters, tokens, and queued events unchanged.
- The original cancellation test now synchronizes on responder entry rather than polling status.
- Final turn/event updates remain conditioned on turn ID, workspace ID, running status, and exact claim token, preserving stale-worker fencing.
- No other correctness, workspace-isolation, or test-weakening finding was identified.

No tests were run as reviewer; independent tester evidence is a separate gate.
