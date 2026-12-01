# Independent review — IL-P3-CHAT-CANCEL-RACE

- Candidate: `52ccc9276ceb0aedbdd159308281656f7aa4de3b`
- Base: `5752bc86be9078f4ebbb6c15b80b2621f1044a98`
- Review context: fresh detached worktree `/tmp/incidentlens-p3-chat-cancel-review-52ccc927`
- Reviewed: 2026-12-01 17:03 UTC
- Result: **CHANGES_REQUIRED**
- Tests run: none (review only)

## Finding

**Medium — finalizer can still become detached on its timeout path.**

`_finalize_cancelled_chat_turn` cancels `finalizer`, waits at most 0.5 seconds, suppresses `TimeoutError`, then returns `False` even if `finalizer.done()` is still false. In that case the task continues after its only strong owner has returned, so the task can perform database work detached and the claimed turn may remain `running`. The same path exists both when the five-second owner deadline expires and when `asyncio.wait_for(...shield(finalizer), timeout=remaining)` times out. The docstring's claim that no database work is left detached is therefore not guaranteed.

The inner `asyncio.timeout(4.0)` requests cancellation but does not impose a database-side statement/command timeout. `backend/app/db.py` creates the async engine without `command_timeout` or statement timeout configuration. If a database operation or session cleanup does not finish within the 0.5-second join, this exact candidate returns with a live task. The new double-cancel test releases the commit gate promptly; it does not exercise a finalizer that remains pending through the deadline and bounded join.

Please retain/reap ownership until the database operation has definitively stopped, or enforce a database-side timeout that guarantees finalizer unwind before return; add a deterministic timeout-path regression asserting the helper never returns while its finalizer task remains live and does not leave the turn running solely due to cancellation.

## Other reviewed areas

- Cancellation before durable claim propagates without mutating queued turns.
- Post-claim setup cancellation is caught and cleared of partial answer/citations.
- Final updates are fenced by turn ID, workspace ID, running status, and claim token.
- The repeated-cancel barrier test checks a single `failed` event and no answer/evidence.
- The stale-claim test verifies the old retry cannot overwrite a newer worker's token/state.
- No rejected candidate is an ancestor of this candidate.
