# Independent exact-SHA review

Candidate: `467e3ba74b80c8eb205ea457760244a35b1af35e`

Result: **REJECTED — high-severity unfenced lease-reclaim race.** `process_chat_one` commits the `running` claim and timestamp at `backend/app/chat_service.py:167–191`; database/evidence loading occurs afterward at `:193–230`, before bounded generation begins at `:253`. A delayed worker can therefore outlive the reclaim lease. Both finalizers update the row and insert terminal/delta events without checking claim ownership (`:274–312`), so a stale claimant can overwrite a replacement worker's result and emit duplicate streams. Require a per-claim token/version with conditional ownership checks at every finalization/event write, or equivalent serialization, and a deterministic concurrent reclaim/finalize race test.

Reviewed positively: citation validation precedes publication; final events/status are atomic; evidence queries/citations are investigation/workspace scoped; replay filters and orders by workspace/turn/event ID; migration and API/UI shape are consistent; `git diff --check` clean. Rejected candidate `bb1e8a1` and source SHA `9a0b9ff` are not ancestors of this clean candidate. Reviewer found untracked test logs in its checkout; they are not in the candidate commit and must be handled as evidence only.
