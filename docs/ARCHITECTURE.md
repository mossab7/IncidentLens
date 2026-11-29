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
