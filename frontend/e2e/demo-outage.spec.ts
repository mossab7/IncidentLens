import { expect, test } from "@playwright/test";

const apiUrl = process.env.TEST_API_URL ?? "http://api:8000";
const userToken = process.env.DEMO_WORKSPACE_TOKEN ?? "dev-owner-token";
const webhookToken = process.env.DEMO_ALERTMANAGER_TOKEN ?? "change-me-in-production";
const runId = process.env.DEMO_RUN_ID ?? "";

test("@demo reports insufficient evidence when configured telemetry providers fail", async ({ page, request }) => {
  test.setTimeout(90_000);
  expect(runId).toMatch(/^[0-9a-f]{32}$/);
  const title = "No evidence while local telemetry providers are stopped";
  const alert = await request.post(`${apiUrl}/api/v1/webhooks/alertmanager`, {
    headers: { "X-Alertmanager-Token": webhookToken },
    data: {
      alerts: [{
        status: "firing",
        fingerprint: `demo-${runId}-provider-outage`,
        startsAt: "2026-01-01T00:00:00Z",
        labels: { alertname: title, severity: "warning", service: "unknown-service" },
        annotations: { summary: title },
      }],
    },
  });
  expect(alert.status()).toBe(202);
  const alertBody = await alert.json() as { alerts: { incident_id: string }[] };
  const incidentId = alertBody.alerts[0]?.incident_id;
  expect(incidentId).toBeTruthy();

  await page.goto("/");
  await page.getByLabel("Bearer credential").fill(userToken);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.locator(".workspace-identity")).toContainText("Workspace: demo");
  const incident = page.getByRole("listitem").filter({ hasText: title });
  await expect(incident).toBeVisible();
  const acceptedRequest = page.waitForResponse((response) =>
    response.request().method() === "POST" &&
    response.url().endsWith(`/api/v1/incidents/${incidentId}/investigations`),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  const accepted = await acceptedRequest;
  expect(accepted.status()).toBe(202);
  const investigation = await accepted.json() as { id: string };
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 60_000 });

  const persisted = await request.get(`${apiUrl}/api/v1/investigations/${investigation.id}`, {
    headers: { Authorization: `Bearer ${userToken}` },
  });
  expect(persisted.status()).toBe(200);
  const result = await persisted.json() as {
    status: string;
    finding: {
      status: string;
      observed_facts: unknown[];
      unknowns: string[];
      evidence: { tool: string; content: { available?: boolean; reason?: string } }[];
    };
  };
  expect(result.status).toBe("completed");
  expect(result.finding.status).toBe("inconclusive");
  expect(result.finding.observed_facts).toEqual([]);
  expect(result.finding.unknowns.length).toBeGreaterThan(0);
  expect(result.finding.evidence).toHaveLength(3);
  expect(result.finding.evidence.map((item) => item.tool).sort()).toEqual([
    "query_logs",
    "query_metrics",
    "search_knowledge",
  ]);
  expect(result.finding.evidence.every((item) => item.content.available === false && item.content.reason)).toBe(true);
  await expect(page.getByText("No confirmed observations were recorded.")).toBeVisible();
  await expect(page.locator(".evidence-card")).toHaveCount(3);
});
