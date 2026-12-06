import { expect, test } from "@playwright/test";

const apiUrl = process.env.TEST_API_URL ?? "http://api:8000";
const userToken = process.env.DEMO_WORKSPACE_TOKEN ?? "dev-owner-token";
const webhookToken = process.env.DEMO_ALERTMANAGER_TOKEN ?? "change-me-in-production";
const runId = process.env.DEMO_RUN_ID ?? "";

test("@demo records a bounded failed investigation when the configured model endpoint is unavailable", async ({ page, request }) => {
  test.setTimeout(90_000);
  expect(runId).toMatch(/^[0-9a-f]{32}$/);
  const title = "No finding while the configured decision provider is unavailable";
  const alert = await request.post(`${apiUrl}/api/v1/webhooks/alertmanager`, {
    headers: { "X-Alertmanager-Token": webhookToken },
    data: {
      alerts: [{
        status: "firing",
        fingerprint: `demo-${runId}-decision-provider-outage`,
        startsAt: "2026-01-01T00:00:00Z",
        labels: { alertname: title, severity: "warning", service: "demo-model-outage" },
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
  await expect(page.getByLabel("Investigation events")).toContainText("failed", { timeout: 60_000 });
  await expect(page.getByText("No structured finding is available for this investigation.")).toBeVisible();

  const persisted = await request.get(`${apiUrl}/api/v1/investigations/${investigation.id}`, {
    headers: { Authorization: `Bearer ${userToken}` },
  });
  expect(persisted.status()).toBe(200);
  const result = await persisted.json() as {
    status: string;
    tool_calls: number;
    finding: Record<string, unknown> | null;
  };
  expect(result.status).toBe("failed");
  expect(result.tool_calls).toBe(0);
  expect(result.finding).toBeNull();
  await expect(page.locator(".evidence-card")).toHaveCount(0);
});
