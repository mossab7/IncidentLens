# Release status and verification record

**Accepted integration branch:** `feat/phase2-planning` includes final status candidate
`34a1a1eb3fca0dce89957695ed0477c22e34b15b`
**Executable code verification SHA:** `7ad316b907a04276f1c9c7833fe7501565ce36c4`
**Snapshot date:** 2026-12-06

**Status:** final roadmap acceptance passed; IncidentLens is locally deployable and is not
production-ready.

This report describes accepted product code at 7ad, release documentation integrated at d772,
and the independently tested/reviewed final status candidate 34a. The README workflow and
real-stack Playwright demo passed from a clean clone at docs candidate
`04800748a100f740b9f1237a12c7abeef0c8d286`.

## Completion

The fixed original requirements inventory has 16 mandatory requirements and two
recommended requirements.

| Measure | Complete | Total | Percentage | Scope |
| --- | ---: | ---: | ---: | --- |
| Mandatory requirements fully implemented | 16 | 16 | 100% | Accepted product tree; exact status candidate `34a1a1eb3fca0dce89957695ed0477c22e34b15b` |
| Mandatory requirements accepted and integrated | 16 | 16 | 100% | `feat/phase2-planning` includes accepted status candidate `34a1a1eb3fca0dce89957695ed0477c22e34b15b` |

R-16 release documentation is independently accepted at candidate dde616d and integrated at
d772. Its clean-clone local workflow passed at docs candidate 048. The product code full gate
is recorded at 7ad; the integrated docs/evidence changes do not alter executable paths. The
IL-P5-RELEASE-DOCS repair counter remains exhausted at 2/2; the post-integration status
repair remains 1/1; the separate reconciliation child completed at 0/1. No active product
repair remains. Recommended chat/Grafana and roles/dashboard requirements are integrated.

## Phase status

| Phase | Status at this snapshot | Evidence summary |
| --- | --- | --- |
| Phase 1: walking skeleton | Accepted and integrated | Integration cf394aff893b64e9a841060d24424c703f1303ac; independent full gate and review recorded in engineering evidence. |
| Phase 2: providers and retrieval | Accepted and integrated | Integration a799902d89f9e61b8ff91b2f0cdc2f71033f8977; real PostgreSQL retrieval evidence also recorded at 165fc04be7ddfdcf058e3ce190378c0094c194be. |
| Phase 3: bounded investigation and model adapters | Accepted and integrated | Tools integration e2ef0f4b7ce9412826846f84506fe35b99d636a1; decision-provider integration 2a13c746f1629b80844c6e39026f1585dae1d1e0. |
| Phase 4: UI and security | Accepted and integrated | UI acceptance includes 3547bd206db17c725e1ce1e5de4d2e15c6646be5; security and role/dashboard work is present in the accepted product tree. |
| Phase 5: demo and evaluations | Accepted and integrated | Seven-scenario demo at 7ad316b; retrieval evaluation at 165fc04; deterministic finding evaluation at f453feee8237da08ec916a6990611876be52bf60. |
| Phase 5: final release docs | Accepted and integrated | Status reconciliation candidate 34a passed independent exact-SHA testing and review; final acceptance and clean-clone real-stack demo are documented at 0480074. |

## Verification at the product snapshot

**Verified:** an independent tester ran the complete gate against exact SHA
7ad316b907a04276f1c9c7833fe7501565ce36c4:

```text
timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh
exit code: 0
2026-12-05T22:10:29Z to 2026-12-05T22:19:46Z
```

Evidence for this result is included with the product snapshot:

- [Independent full-gate report](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/RESULT.md)
- [Redacted full-gate log](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/verify-redacted.log)
- [Gate stage summary](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/stage-results.md)

The report records 224 unit tests, 84 real-PostgreSQL integration tests, frontend lint,
TypeScript checks and production build, Compose validation/build, 24 primary Playwright
tests, seven Grafana role-auth tests, four Grafana browser tests, the seven-scenario demo,
telemetry-outage and model-outage browser checks, an interactive host-origin browser check,
and agent-setup verification. The exact-SHA reviewer approved the integrated candidate:

- [Independent exact-SHA reviewer report](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/reviewer/REPORT.md)

An earlier full-gate attempt on the same SHA exited 137 during Grafana E2E before producing
an assertion result. The focused Grafana suite and a fresh independent full-gate rerun passed.
The original exit-137 cause remains unresolved; see the
[first-run diagnostic report](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-1/report.md)
and [focused Grafana run](engineering/evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/focused-grafana-diagnostic/RESULT.md).

## Clean-clone deployment verification

The README workflow was followed from a fresh local clone at documentation candidate
`04800748a100f740b9f1237a12c7abeef0c8d286`, using the default `.incidentlens-demo`
state directory and no host environment overrides. The clone was clean at the exact SHA.
The candidate differs from accepted code SHA `7ad316b907a04276f1c9c7833fe7501565ce36c4`
only in README/docs/evidence paths.

- `scripts/demo.sh up`: exit 0; Compose build, migrations, health/readiness and dynamically
  allocated loopback frontend startup succeeded.
- `scripts/demo.sh list`: exit 0.
- `scripts/demo.sh scenario checkout-5xx`: exit 0; a real incident was created through the
  instrumented workload and Alertmanager/API route.
- API `/healthz`, API `/readyz`, and frontend `/`: HTTP 200.
- `scripts/demo.sh test`: exit 0. Playwright passed the seven-scenario real frontend/API/
  investigation/SSE journey, telemetry-outage case, and model-outage case.
- `scripts/demo.sh down`: exit 0; the run's containers, network, and volumes were removed.
  Post-cleanup checks found zero owned containers or networks and a clean tracked checkout.

Detailed commands, timestamps, logs, and results are in the
[clean-clone evidence](engineering/evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/clean-clone-default/RESULT.md).
This validates local deterministic-provider deployment only. It does not validate external
LLM services or production deployment.

## Evaluation results and limits

The deterministic retrieval corpus reported:

| Method | Recall@5 | MRR | p50 latency | p95 latency |
| --- | ---: | ---: | ---: | ---: |
| Lexical | 0.1 | 0.100 | 2.024 ms | 4.554 ms |
| Vector | 0.9 | 0.770 | 4.099 ms | 9.729 ms |
| Hybrid | 0.9 | 0.770 | 8.422 ms | 18.576 ms |

These measurements come from a small synthetic corpus and a deterministic token-hash
embedding fixture. They do not establish production retrieval quality or latency, and hybrid
retrieval did not outperform vector retrieval in this measurement. The
[retrieval report](evaluation/results/retrieval-benchmark-v1.md) contains these results.

The finding evaluator is deterministic and offline. Its tests cover evidence references,
unsupported claims, causal overstatement, insufficient evidence, recommendations, and
hostile retrieved text. It checks the output contract; it is not an evaluation of real-model
quality. See [finding evaluation methodology](evaluation/FINDINGS_EVAL.md) and
[the recorded evaluator output](evaluation/findings-eval-report.json).

No live external OpenAI-compatible, Ollama decision, embedding, or production Grafana
service validation is claimed. The demo and automated outage cases use local services and
deterministic fixtures. External provider behavior remains unverified.

## Why this is not production-ready

- Built-in credentials, the default database password, and development security mode are
  local fixtures. They must not be reused or exposed.
- Production mode validates configured workspace and webhook credentials, but IncidentLens
  does not issue identities or provide accounts, invitations, SSO, token rotation, or a
  production login UI. A trusted identity and credential-delivery boundary must be provided
  by the deployment owner.
- The checked-in Compose files support development, tests, and demonstration. A production
  topology, secret-management setup, operational SLOs, backup/restore procedure, and
  production-scale service verification have not been accepted.
- The local clean-clone demo passed at docs candidate 0480074. Production deployment,
  operational SLOs, secret management, backup/restore, and production-scale verification
  remain unverified.
- External model and provider behavior has not been validated against live services.

## Final acceptance and publication

The accepted product branch is `feat/phase2-planning`; executable code at 7ad passed the full
gate, release docs at dde were independently accepted and integrated at d772, and status candidate
34a passed exact-SHA tester/reviewer acceptance. A bounded remote query at 2026-12-06 01:53:48 UTC
observed `origin/feat/phase2-planning` at 34a. The historical 34a push command/result were not
retained, so this is recorded as a current-ref observation only. The d772 push and remote-query
record is linked from [`PUSH_LOG.md`](engineering/PUSH_LOG.md). No PR was merged or direct promotion
attempted.

## Remaining work

No mandatory roadmap requirement remains. The final acceptance audit is [recorded here](engineering/evidence/IL-P5-FINAL-ACCEPTANCE/34a1a1eb3fca0dce89957695ed0477c22e34b15b/RESULT.md). Live external model/provider behavior and production identity, deployment operations, SLOs, and backup/restore remain unverified or absent. These limitations are not evidence of production readiness.

The local product is not production-ready. Live external provider behavior, production
identity/deployment controls, operational SLOs, and backup/restore remain unverified or absent.
