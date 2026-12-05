import { expect, test } from "./fixtures";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isExpectedPrometheusOutage(status: number, payload: unknown): boolean {
  if (status !== 400 || !isRecord(payload) || !isRecord(payload.results)) return false;
  const result = payload.results.A;
  if (!isRecord(result)) return false;
  if (result.refId !== undefined && result.refId !== "A") return false;
  if (result.errorSource !== "downstream" || result.status !== 502) return false;
  if (typeof result.error !== "string" || result.error.trim().length === 0) return false;

  const error = result.error;
  const exactPrometheusQueryUrl = /http:\/\/prometheus:9090\/api\/v1\/query(?:[?#\s"'<>]|$)/;
  const concreteNetworkFailure = /(?:\blookup\s+prometheus\b|\bno such host\b|\bname or service not known\b|\btemporary failure in name resolution\b|\bconnection refused\b|\beconnrefused\b|\bservice unavailable\b|\bupstream unavailable\b|\bhost unavailable\b|\btimed?\s+out\b|\btimeout\b)/i;
  return exactPrometheusQueryUrl.test(error) && concreteNetworkFailure.test(error);
}

test("@grafana reports a bounded datasource error when Prometheus is unavailable", async ({ request }) => {
  const grafanaAuth = `Basic ${Buffer.from("admin:grafana-test-only").toString("base64")}`;
  const response = await request.post("http://grafana:3000/api/ds/query", {
    headers: { Authorization: grafanaAuth },
    timeout: 15_000,
    data: {
      from: "now-1m",
      to: "now",
      queries: [{
        refId: "A",
        datasource: { type: "prometheus", uid: "incidentlens-prometheus" },
        expr: 'max(up{job="prometheus"})',
        instant: true,
        range: false,
        intervalMs: 1000,
        maxDataPoints: 1000,
      }],
    },
  });
  const body = await response.text();
  const safeBody = body.replaceAll(grafanaAuth, "[redacted]").replaceAll("grafana-test-only", "[redacted]");
  expect(response.status(), `Expected Grafana's datasource-query failure status with provider details: ${safeBody.slice(0, 1200)}`).toBe(400);
  expect(body).not.toContain("grafana-test-only");
  const payload: unknown = JSON.parse(body);
  expect(isExpectedPrometheusOutage(response.status(), payload), safeBody.slice(0, 1200)).toBe(true);
  expect(body).not.toContain(grafanaAuth);
});

test("@grafana outage contract rejects malformed, unrelated, and boundary-mismatched errors", () => {
  const validError = 'Get "http://prometheus:9090/api/v1/query?query=max(up)": dial tcp: lookup prometheus on 127.0.0.11:53: no such host';
  const result = { refId: "A", errorSource: "downstream", status: 502, error: validError };
  const payload = (value: unknown) => ({ results: { A: { ...result, error: value } } });

  expect(isExpectedPrometheusOutage(400, { results: { A: result } })).toBe(true);

  const invalidCases: Array<{ label: string; status?: number; body: unknown }> = [
    { label: "wrong HTTP status", status: 200, body: { results: { A: result } } },
    { label: "missing result A", body: { results: { B: result } } },
    { label: "wrong result refId", body: { results: { A: { ...result, refId: "B" } } } },
    { label: "wrong nested status", body: { results: { A: { ...result, status: 200 } } } },
    { label: "wrong error source", body: { results: { A: { ...result, errorSource: "plugin" } } } },
    { label: "missing error", body: { results: { A: { refId: "A", errorSource: "downstream", status: 502 } } } },
    { label: "empty error", body: payload("  ") },
    { label: "object error", body: payload({ message: validError }) },
    { label: "array error", body: payload([validError]) },
    { label: "wrong Prometheus port", body: payload(validError.replace(":9090/", ":9091/")) },
    { label: "lookalike Prometheus host", body: payload(validError.replace("prometheus:9090", "prometheus-other:9090")) },
    { label: "URL path lacks a boundary", body: payload(validError.replace("/query?", "/queryevil?")) },
    { label: "unrelated nested text", body: { results: { A: { ...result, error: { diagnostics: validError, message: "failed" } } } } },
    { label: "generic connect text is not a concrete failure", body: payload('could not connect to http://prometheus:9090/api/v1/query?query=max(up)') },
    { label: "array results are malformed", body: { results: [result] } },
  ];

  for (const invalidCase of invalidCases) {
    expect(
      isExpectedPrometheusOutage(invalidCase.status ?? 400, invalidCase.body),
      invalidCase.label,
    ).toBe(false);
  }
});
