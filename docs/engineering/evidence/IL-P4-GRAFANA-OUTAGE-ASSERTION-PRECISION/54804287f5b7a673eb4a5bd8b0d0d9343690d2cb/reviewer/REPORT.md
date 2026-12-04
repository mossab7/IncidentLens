# Independent review — IL-P4-GRAFANA-OUTAGE-ASSERTION-PRECISION

**Status:** CHANGES_REQUIRED
**Role:** Independent read-only reviewer
**Candidate:** `54804287f5b7a673eb4a5bd8b0d0d9343690d2cb`
**Base:** `81be328b383463f3213473a8b3aa5d9938699764`
**Worktree:** `/tmp/incidentlens-p4-grafana-outage-reviewer-5480428`

## Finding

- **MEDIUM — `frontend/e2e/grafana.spec.ts:113`:** The healthy-response check only confirms `frame.data.values` is an array. An empty array passes, so a frame with schema fields but no returned values is accepted as a healthy actual Prometheus query. Assert the required nonempty data-values shape (at minimum, `frame.data.values.length > 0`) to make this positive contract fail closed.

## Review criteria

- The outage helper requires HTTP 400, an object `results.A`, downstream error source, nested status 502, and a nonempty string error. Its URL regex uses the exact `http://prometheus:9090/api/v1/query` host, port, and path with an explicit following boundary. The concrete failure terms include DNS, refused, unavailable, and timeout cases; generic `connect` alone is rejected.
- The negative predicate cases meaningfully exercise the helper against wrong status, missing result, wrong refId/status/source, absent/empty/object/array errors, malformed results array, wrong port, lookalike hostname, path-boundary mismatch, unrelated nested text, and generic connect text. The specified host/port/path lookalikes do not pass the regexes.
- The outage E2E continues to issue a real HTTP POST to the Grafana fixture. The fixture runner stops Prometheus before invoking this spec; no mock replaces the actual response. Authorization redaction and response-body checks remain in place.
- Scope is limited to `frontend/e2e/grafana-outage.spec.ts` and `frontend/e2e/grafana.spec.ts`. No new secrets, source behavior changes, or unrelated changes were found. The request is sequential in the fixture runner, with no new race introduced by this diff.

## Ancestry note

The candidate directly descends from `81be328b383463f3213473a8b3aa5d9938699764`. The inherited Grafana recovery chain immediately before it includes `feb2493afb8074efe27b028539b063de41411072`, `43fa0e6fcef303be740a5e6710b776cd6a72261d`, `33bd981ac9b78d0a77d8c5930c383ede0db6b4e8`, `5f2cdbc378907bbe42ce084a9b758514bc0a448d`, `94c3b54ef656453dfaaefc079d218155cb9ddfdd`, and `b2834c3f45dbdaf6fabc207a0822acb54c60efa9`. This inherited ancestry is not approval for the current candidate. The base-to-candidate diff adds only the two files listed above and introduces none of those historical SHAs; they remain ancestors through the base.

## Commands and limits

- Read `docs/engineering/roles/reviewer.md`, inspected the exact base-to-candidate diff and relevant Grafana fixture runner/configuration.
- `git diff --check 81be328b383463f3213473a8b3aa5d9938699764 54804287f5b7a673eb4a5bd8b0d0d9343690d2cb` — exit 0.
- Tests were not run, as instructed. This is a source review of the frozen SHA; no source files were modified.
