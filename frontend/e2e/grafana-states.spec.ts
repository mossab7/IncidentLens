import { expect, test } from "./fixtures";

type PrometheusValue = { value?: [number, string] };

test("@grafana live no-data, scrape-failure, and stale-sample states are bounded", async ({ request }) => {
  const query = async (expression: string, evaluationTime?: number): Promise<PrometheusValue[]> => {
    const url = new URL("http://prometheus:9090/api/v1/query");
    url.searchParams.set("query", expression);
    if (evaluationTime !== undefined) url.searchParams.set("time", String(evaluationTime));
    const response = await request.get(url.href, { timeout: 10_000 });
    expect(response.status()).toBe(200);
    const body = await response.json() as {
      status?: string;
      data?: { result?: PrometheusValue[] };
    };
    expect(body.status).toBe("success");
    return body.data?.result ?? [];
  };

  await expect.poll(async () => {
    const result = await query('max(up{job="incidentlens-api"})');
    return result[0]?.value ? Number(result[0].value[1]) : null;
  }, { timeout: 15_000 }).toBe(0);

  const noTraffic = await query(
    'sum by (route) (rate(incidentlens_api_requests_total{route="/never-a-real-route"}[5m]))',
  );
  expect(noTraffic).toEqual([]);

  const futureEvaluation = Date.now() / 1000 + 61;
  const staleAge = await query(
    'max(time() - timestamp(up{job="incidentlens-api"}))',
    futureEvaluation,
  );
  expect(Number(staleAge[0]?.value?.[1])).toBeGreaterThan(60);

  const grafanaAuth = `Basic ${Buffer.from("admin:grafana-test-only").toString("base64")}`;
  const dashboardResponse = await request.get(
    "http://grafana:3000/api/dashboards/uid/incidentlens_api",
    { headers: { Authorization: grafanaAuth } },
  );
  expect(dashboardResponse.status()).toBe(200);
  const dashboard = await dashboardResponse.json() as {
    dashboard?: { panels?: {
      title?: string;
      fieldConfig?: { defaults?: {
        noValue?: string;
        mappings?: { options?: Record<string, { text?: string }> }[];
        thresholds?: { steps?: { value?: number | null; color?: string }[] };
      } };
    }[] };
  };
  const panels = dashboard.dashboard?.panels ?? [];
  const apiStatus = panels.find((panel) => panel.title === "API scrape status");
  expect(apiStatus?.fieldConfig?.defaults?.mappings?.[0]?.options?.["0"]?.text)
    .toBe("API/provider failure");
  const requestRate = panels.find((panel) => panel.title === "API request rate by route");
  expect(requestRate?.fieldConfig?.defaults?.noValue).toBe("No recent API traffic");
  const scrapeAge = panels.find((panel) => panel.title === "Scrape data age (stale after 60s)");
  expect(scrapeAge?.fieldConfig?.defaults?.thresholds?.steps)
    .toContainEqual({ color: "red", value: 60 });
});
