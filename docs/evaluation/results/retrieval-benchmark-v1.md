# Retrieval benchmark result

Generated: `2026-11-30T21:22:24.839853+00:00`
Corpus: `incidentlens-retrieval-benchmark-v1` (SHA-256 `b688b7201c3704fa6078aaf34beea1fb59d9e2e22297da556d0bb994a10afdc8`)
Environment: PostgreSQL `16.16 (Debian 16.16-1.pgdg12+1)`, pgvector `0.8.7`, Python `3.11.2`.

## Ranking quality

| Method | Recall@1 | Recall@3 | Recall@5 | MRR | nDCG@1 | nDCG@3 | nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| lexical | 0.100 | 0.100 | 0.100 | 0.100 | 0.100 | 0.100 | 0.100 |
| vector | 0.700 | 0.800 | 0.900 | 0.770 | 0.700 | 0.763 | 0.802 |
| hybrid | 0.700 | 0.800 | 0.900 | 0.770 | 0.700 | 0.763 | 0.802 |

## Retrieval latency

| Method | Samples | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: |
| lexical | 50 | 2.024 | 4.554 |
| vector | 50 | 4.099 | 9.729 |
| hybrid | 50 | 8.422 | 18.576 |

## Limitations

- The corpus and judgments are small, synthetic, hand-authored fixtures.
- The token-hash embedding fixture is deterministic and is not a semantic embedding model.
- Scores describe this corpus only and do not establish production retrieval quality.
- Latency is a local test-environment observation, not a production performance claim.
- One document maps to one short chunk in this corpus; large multi-chunk sources are not represented.
