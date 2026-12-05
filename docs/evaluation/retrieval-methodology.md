# Retrieval evaluation methodology

The versioned corpus in `tests/evaluation/retrieval_benchmark_corpus.json` contains
hand-authored synthetic incident-response passages and hand-labeled relevant document keys.
It is CC0-1.0 project-created fixture data; it contains no customer telemetry, logs, or
documents. The corpus file SHA-256 and document/query/judgment counts are recorded in each
generated result artifact.

## Run

Apply migrations to an isolated PostgreSQL database with pgvector enabled, then run:

```bash
make evaluate-retrieval \
  TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:55434/incidentlens \
  EVAL_REPETITIONS=5
```

The command creates one uniquely named workspace, ingests the corpus through the same
ingestion service used by the application, measures retrieval, and deletes that workspace
before returning. The target database must be disposable or reserved for evaluation. It does
not create or drop databases. The command writes a JSON result and a Markdown summary under
`docs/evaluation/results/` by default; set `EVAL_OUTPUT` to select another JSON path.

The script uses three retrieval methods: PostgreSQL full-text lexical ranking, pgvector cosine
ranking with the checked-in deterministic token-hash embedding fixture, and the application’s
reciprocal-rank-fused hybrid path. Each query/method receives one warm-up run followed by five
measured repetitions by default. Quality metrics are averaged over queries at K=1, 3, and 5:
Recall@K, mean reciprocal rank (MRR), and binary nDCG@K. Latency samples cover query embedding
and retrieval database work but exclude ingestion. p50/p95 use linear interpolation over the
sorted measured samples.

The result records corpus and dependency versions, PostgreSQL and pgvector versions, runtime
environment, method settings, quality metrics, and timing observations. Results can differ
with database version, machine load, query planner, and fixture updates; the committed result
is a reproducibility example, not a performance service-level objective.

## Limits

The corpus and judgments are small, synthetic, curated fixtures. The token-hash embedding is
not a semantic model. These measurements support ranking regression analysis on this fixture;
they do not demonstrate production semantic relevance, representative incident coverage, or
production latency. Real retrieval quality requires a larger, independently judged corpus
with provenance and domain-owner review. Latency needs a controlled deployment-like benchmark
environment before it can be compared to production targets. No external model credentials or
network services are used.
