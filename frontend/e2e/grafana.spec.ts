import { authenticate, expect, test } from "./fixtures";

test("@grafana real HTTP discovery renders only allowlisted links from the trusted origin", async ({ page, request, workspace }) => {
  const apiBase = process.env.TEST_API_URL ?? "http://api:8000";
  const created = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: workspace.ownerAuthorization },
    data: { title: "Payments", severity: "critical", labels: { service: "payments", secret: "do-not-link" } },
  });
  expect(created.status()).toBe(201);
  const incident = await created.json() as { id: string };
  const discovery = await request.get(`${apiBase}/api/v1/incidents/${incident.id}/grafana/dashboards?q=Payments`, {
    headers: { Authorization: workspace.ownerAuthorization },
  });
  expect(discovery.status()).toBe(200);
  expect(await discovery.json()).toEqual({
    dashboards: [{
      uid: "payments_42",
      title: "Payments API",
      href: "https://grafana.example.test/d/payments_42?var-service=payments",
    }],
  });
  const url = `${apiBase}/api/v1/incidents/${incident.id}/grafana/dashboards?q=Payments`;
  const crossWorkspace = await request.get(url, {
    headers: { Authorization: workspace.secondaryAuthorization },
  });
  const unauthenticated = await request.get(url);
  const oversized = await request.get(
    `${apiBase}/api/v1/incidents/${incident.id}/grafana/dashboards?q=${"x".repeat(101)}`,
    { headers: { Authorization: workspace.ownerAuthorization } },
  );
  expect(crossWorkspace.status()).toBe(404);
  expect(unauthenticated.status()).toBe(401);
  expect(oversized.status()).toBe(422);
  await authenticate(page, workspace.ownerToken);
  const incidentRow = page.getByRole("listitem").filter({ hasText: "Payments" }).first();
  await incidentRow.getByRole("button", { name: "Grafana dashboards" }).click();
  const link = page.getByRole("link", { name: "Payments API" });
  await expect(link).toHaveAttribute(
    "href",
    "https://grafana.example.test/d/payments_42?var-service=payments",
  );
  await expect(page.getByRole("link", { name: "Internal only" })).toHaveCount(0);
  const monitoring = await request.get(`${apiBase}/api/v1/monitoring/dashboard`, {
    headers: { Authorization: workspace.ownerAuthorization },
  });
  expect(monitoring.status()).toBe(200);
  expect(await monitoring.json()).toEqual({
    dashboard: {
      uid: "incidentlens_api",
      title: "IncidentLens API",
      href: "https://grafana.example.test/d/incidentlens_api",
    },
  });
  await expect(page.getByRole("link", { name: "IncidentLens self-monitoring dashboard" })).toHaveAttribute(
    "href",
    "https://grafana.example.test/d/incidentlens_api",
  );

  const metricProbeId = "00000000-0000-0000-0000-000000000001";
  const metricProbe = await request.get(`${apiBase}/api/v1/incidents/${metricProbeId}`, {
    headers: { Authorization: workspace.ownerAuthorization },
  });
  expect(metricProbe.status()).toBe(404);
  const promQuery = new URL("http://prometheus:9090/api/v1/query");
  promQuery.searchParams.set(
    "query",
    'incidentlens_api_requests_total{route="/api/v1/incidents/{incident_id}",method="GET",status="404"}',
  );
  await expect.poll(async () => {
    const response = await request.get(promQuery.href);
    if (response.status() !== 200) return 0;
    const body = await response.json() as { data?: { result?: { value?: [number, string] }[] } };
    return Number(body.data?.result?.[0]?.value?.[1] ?? 0);
  }, { timeout: 30_000 }).toBeGreaterThan(0);

  const grafanaAuth = `Basic ${Buffer.from("admin:grafana-test-only").toString("base64")}`;
  const healthyDatasourceQuery = await request.post("http://grafana:3000/api/ds/query", {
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
  expect(healthyDatasourceQuery.status()).toBe(200);
  const healthyQueryBody = await healthyDatasourceQuery.json() as {
    results?: Record<string, {
      error?: unknown;
      frames?: {
        schema?: { refId?: unknown; fields?: unknown };
        data?: { values?: unknown };
      }[];
    }>;
  };
  const healthyResult = healthyQueryBody.results?.A;
  expect(healthyResult).toBeDefined();
  expect(healthyResult?.error).toBeUndefined();
  const healthyFrames = healthyResult?.frames ?? [];
  expect(healthyFrames.length).toBeGreaterThan(0);
  for (const frame of healthyFrames) {
    expect(frame.schema?.refId).toBe("A");
    if (!Array.isArray(frame.schema?.fields)) throw new Error("Expected Grafana frame schema fields to be an array");
    expect(frame.schema.fields.length).toBeGreaterThan(0);
    if (!Array.isArray(frame.data?.values)) throw new Error("Expected Grafana frame values to be an array");
    expect(frame.data.values.length).toBeGreaterThan(0);
  }

  await expect.poll(async () => {
    const dashboard = await request.get("http://grafana:3000/api/dashboards/uid/incidentlens_api", {
      headers: { Authorization: grafanaAuth },
    });
    if (dashboard.status() !== 200) return false;
    const body = await dashboard.json() as { dashboard?: { panels?: { title?: string; targets?: { expr?: string }[]; fieldConfig?: { defaults?: { noValue?: string; thresholds?: { steps?: { value?: number | null; color?: string }[] } } } }[] } };
    const panels = body.dashboard?.panels ?? [];
    return panels.some((panel) => panel.title === "API request rate by route" && panel.targets?.some((target) => target.expr?.includes("incidentlens_api_requests_total")))
      && panels.some((panel) => panel.title === "API request latency (p95)" && panel.targets?.some((target) => target.expr?.includes("incidentlens_api_request_duration_seconds_bucket")))
      && panels.some((panel) => panel.title === "API scrape status" && panel.fieldConfig?.defaults?.noValue === "No scrape data")
      && panels.some((panel) => panel.title === "Scrape data age (stale after 60s)" && panel.fieldConfig?.defaults?.thresholds?.steps?.some((step) => step.value === 60 && step.color === "red"))
      && panels.some((panel) => panel.title === "Prometheus provider status" && panel.fieldConfig?.defaults?.noValue === "No provider scrape data" && panel.targets?.some((target) => target.expr === 'max(up{job="prometheus"})'));
  }, { timeout: 30_000 }).toBe(true);
});
