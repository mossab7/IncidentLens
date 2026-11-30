# Independent integration review: retrieval evaluation

- Task: IL-P5-RETRIEVAL-INTEGRATION-REVIEW
- Role: independent reviewer
- Candidate: `165fc04be7ddfdcf058e3ce190378c0094c194be`
- Base: `2a13c746f1629b80844c6e39026f1585dae1d1e0`
- Reviewed: 2026-11-30T21:31:05Z
- Result: APPROVED

## Scope and findings

Verified `HEAD` equals the exact candidate SHA. The candidate adds a benchmark command, corpus, methodology and result artifact; the only existing retrieval test change asserts nDCG alongside its existing real-database Recall@3/MRR checks. P3 investigation/provider/tool code is unchanged from the accepted base. `git diff --check 2a13c746f1629b80844c6e39026f1585dae1d1e0..165fc04be7ddfdcf058e3ce190378c0094c194be` exited 0. The worktree had no tracked or staged changes before this report was written.

The benchmark creates a uniquely named workspace, scopes lexical/vector/hybrid retrieval to its workspace, and restricts cleanup to that exact workspace ID. It does not create/drop the target database or mutate other workspace data. It uses the application ingestion service, deterministic test-only token-hash embeddings, PostgreSQL full-text ranking, pgvector cosine ranking, and the production hybrid retrieval function. Relevance scoring correctly computes Recall@K and binary nDCG@K from the top K; MRR uses the first relevant rank. The corpus validates unique document keys and relevant labels.

The versioned JSON result records the corpus hash, provenance/license/counts, database and dependency versions, embedding fixture version/dimensions, warmup/repetition settings, query rankings, quality metrics, and p50/p95 measurements. The methodology documents the local latency scope and limitations. The checked-in result is candid: on this small synthetic corpus lexical Recall@5 is 0.1 and vector/hybrid Recall@5 is 0.9; hybrid does not outperform vector here, and hybrid latency is higher. Documentation explicitly avoids production quality/latency claims.

No correctness, security, maintainability, or integration findings require changes.

## Verification evidence

- `git rev-parse HEAD` — `165fc04be7ddfdcf058e3ce190378c0094c194be`.
- `git diff --check 2a13c746f1629b80844c6e39026f1585dae1d1e0..165fc04be7ddfdcf058e3ce190378c0094c194be` — exit 0 at 2026-11-30T21:31:05Z.
- Full `scripts/verify.sh` and the independent real-PostgreSQL benchmark command were delegated to the independent tester and are not claimed by this review; those results remain a separate required gate.

## Scope limit

This report reviews source and the committed measured artifact. It does not independently rerun PostgreSQL evaluation or the full verification gate.
