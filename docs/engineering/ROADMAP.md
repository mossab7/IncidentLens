# Engineering roadmap

| ID | Priority | Dependencies | Acceptance criteria | State |
| --- | --- | --- | --- | --- |
| IL-INFRA-SETUP | P0 | None | Roles, degraded sequential execution, gates, recovery evidence | completed with native durable-handle limitation tracked separately |
| ORCH-STATE-DB-MIGRATION | P0 | None | Back up/import task history into SQLite; validate DAG/transitions; generate JSON/PROGRESS exports idempotently | ready; prior JSON snapshot archived, native-agent runtime capability remains a separate external blocker |
| IL-P1-VERIFY | P0 | IL-INFRA-SETUP | Real DB, SSE, worker recovery, browser flow, CI gate | completed at cf394aff893b64e9a841060d24424c703f1303ac; independent full gate and review passed |
| IL-P2-PROVIDERS | P1 | IL-P1-VERIFY | SSRF-safe Prometheus/Loki adapters with tests | completed in a799902d89f9e61b8ff91b2f0cdc2f71033f8977; independent test/review passed |
| IL-P2-RAG | P1 | IL-P1-VERIFY | Knowledge ingestion and measured hybrid retrieval | completed in a799902d89f9e61b8ff91b2f0cdc2f71033f8977; independent test/review passed |
| IL-P3-TOOLS | P1 | IL-P2-PROVIDERS, IL-P2-RAG | Bounded schema-validated investigation tools and evidence-backed findings | completed at e2ef0f4b7ce9412826846f84506fe35b99d636a1; independent test/review and integrated gate passed |
| IL-P3-LLM | P1 | IL-P3-TOOLS | OpenAI-compatible and Ollama decision providers; deterministic mode retained; cumulative overall deadline and truthful partial failure state | completed at 2a13c746f1629b80844c6e39026f1585dae1d1e0; exact SHA full gate and independent review passed |
| IL-P3-CHAT | P2 | IL-P3-LLM | Workspace-scoped persisted chat; bounded HTTP stream; safe cancellation/reconnect; evidence citations or explicit insufficiency | ready; architect criteria recorded |
| IL-P3-GRAFANA | P2 | IL-P3-LLM | Configured Grafana discovery/safe links with workspace auth, SSRF bounds and encoded variables | ready; architect criteria recorded |
| IL-P4-UI | P1 | IL-P3-LLM, IL-P3-CHAT, IL-P3-GRAFANA | Incident/detail/investigation/knowledge views; accessible responsive themes; replay/reconnect | planned; architecture criteria recorded |
| IL-P4-SECURITY | P1 | IL-P3-LLM, IL-P3-CHAT, IL-P3-GRAFANA | Production fail-closed auth boundary, workspace isolation, rate/resource limits and security regressions | planned; architecture criteria recorded |
| IL-P5-DEMO | P1 | IL-P4-UI, IL-P4-SECURITY | Reproducible instrumented demo with seven scenarios and reset | pending |
| IL-P5-RETRIEVAL-EVAL | P1 | IL-P2-RAG, IL-P3-TOOLS | Reproducible real-DB corpus evaluation with lexical/vector/hybrid metrics, latency, report and limitations | completed at 165fc04; full integrated gate, independent review and isolated real-DB rerun passed |
| IL-P5-INVESTIGATION-EVAL | P1 | IL-P2-RAG, IL-P3-TOOLS | Deterministic finding/citation/unsupported-claim/insufficient-evidence evaluation | ready; retrieval benchmark dependency is complete |
| IL-P4-ROLES-DASHBOARD | P2 | IL-P4-UI, IL-P4-SECURITY, IL-P3-GRAFANA | Expanded workspace roles and a self-monitoring dashboard | pending; SHOULD scope |
| IL-P4-ROLES-DASHBOARD | P2 | IL-P4-UI, IL-P4-SECURITY, IL-P3-GRAFANA | Expanded workspace roles and a self-monitoring dashboard | pending; SHOULD scope |
| IL-P5-RELEASE-DOCS | P1 | IL-P5-DEMO, IL-P5-RETRIEVAL-EVAL, IL-P5-INVESTIGATION-EVAL | Clean-clone deployment/troubleshooting docs and verified/unverified final report | pending |
