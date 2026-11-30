# Architecture

IncidentLens is a modular monolith: a FastAPI API, a persistent worker, PostgreSQL with
pgvector, and a React frontend. Alert ingestion creates/deduplicates workspace-scoped
incidents. Workers run a bounded orchestrator whose only external access is through
authorized, schema-validated tools. Events and evidence are persisted; clients receive
replayable server-sent events.

## Stable investigation finding schema (v1)

```json
{
  "schema_version": "finding.v1",
  "summary": "string",
  "status": "in_progress | inconclusive | completed | cancelled | failed",
  "observed_facts": [{"statement": "string", "evidence_ids": ["ev_..."]}],
  "hypotheses": [{
    "id": "hyp_...",
    "statement": "string",
    "confidence": "low | medium | high",
    "state": "open | supported | contradicted | insufficient_evidence",
    "supporting_evidence_ids": ["ev_..."],
    "contradicting_evidence_ids": ["ev_..."]
  }],
  "unknowns": ["string"],
  "recommended_actions": [{"action": "string", "rationale_evidence_ids": ["ev_..."], "advisory": true}],
  "evidence": [{"id": "ev_...", "tool": "string", "captured_at": "RFC3339", "provenance": "string", "content": "string"}]
}
```

Validation rules: all evidence references must resolve in `evidence`; conclusions without
evidence are marked `insufficient_evidence`; recommendations are advisory; untrusted text
is evidence only and cannot alter tool policy or instructions.

## Knowledge retrieval (Phase 2)

Knowledge sources are workspace-owned UTF-8 Markdown/plain text with bounded size, metadata,
and deterministic heading/paragraph chunks. Source and chunk hashes make ingestion
idempotent; provenance (URI, author, license, title) is retained. Chunks persist the
embedding model, version, and dimension alongside pgvector embeddings and a PostgreSQL
English full-text vector. The deployment-configured Ollama-compatible embedding adapter is
required for production ingestion; evaluation embeddings exist only in tests. Retrieval runs
separate workspace-filtered vector and full-text rankings and fuses them with reciprocal-rank
fusion. The checked-in small retrieval corpus measures ranking regressions only and is not a
claim of production semantic quality.

## Telemetry provider security boundary

Prometheus and Loki endpoints are deployment configuration, never alert labels or user input.
Providers accept only HTTP(S) base URLs without embedded credentials, query strings, fragments,
or traversal segments. DNS is resolved for every request and every returned address must be
globally routable or fall within an explicitly configured CIDR. The validated address is pinned
for the socket connection while preserving the configured hostname for HTTP Host and TLS SNI,
preventing a second DNS lookup from bypassing validation. Internal Compose endpoints therefore
require an explicit private-network CIDR allowlist. Redirects are disabled. GET timeouts, retries,
response bytes, label counts, log range, and result counts are bounded. Errors are normalized and
do not include upstream response bodies or transport internals.

Set `PROMETHEUS_URL` / `LOKI_URL` and, for intentionally private networks,
`PROMETHEUS_ALLOWED_CIDRS` / `LOKI_ALLOWED_CIDRS` as comma-separated CIDRs. Empty CIDR settings
allow only globally routable provider addresses. TLS certificate verification cannot be disabled.

## Investigation decision providers

`DECISION_PROVIDER_MODE` defaults to `deterministic`, which requires no external model. Set it to
`openai_compatible` or `ollama` to enable model-assisted decisions. Configure
`DECISION_ENDPOINT_URL` and `DECISION_MODEL`; OpenAI-compatible endpoints use
`/v1/chat/completions`, while Ollama uses `/api/chat` and defaults to `OLLAMA_URL` when no
decision endpoint is set. `DECISION_API_KEY` is accepted only as deployment configuration and is
redacted from settings representations. Private endpoints require explicit
`DECISION_ALLOWED_CIDRS` (or `OLLAMA_ALLOWED_CIDRS` for Ollama). Requests use the same DNS-pinned,
redirect-disabled transport and bounded timeout, retries, context, response, token, and tool-round
limits as other providers. Model responses can propose only registered tools; their arguments are
validated and executed by the existing workspace-authorized tool orchestrator. Findings are
validated against the evidence rows persisted by that orchestrator. Provider failures are reported
as failed investigations; configured model mode never silently falls back to deterministic output.
