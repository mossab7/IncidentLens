# Engineering roadmap

| ID | Priority | Dependencies | Acceptance criteria | State |
| --- | --- | --- | --- | --- |
| IL-INFRA-SETUP | P0 | None | Roles, durable state, gates, launch/recovery, smoke evidence | active |
| IL-P1-VERIFY | P0 | IL-INFRA-SETUP | Real DB, SSE, worker recovery, browser flow, CI gate | pending |
| IL-P2-PROVIDERS | P1 | IL-P1-VERIFY | SSRF-safe Prometheus/Loki adapters with tests | pending |
| IL-P2-RAG | P1 | IL-P1-VERIFY | Knowledge ingestion and measured hybrid retrieval | pending |
