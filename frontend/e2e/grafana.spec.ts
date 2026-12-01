import { expect, test } from "@playwright/test";

test("@grafana real HTTP discovery renders only allowlisted links from the trusted origin", async ({ page, request }) => {
  const apiBase = process.env.TEST_API_URL ?? "http://api:8000";
  const created = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: "Bearer dev-owner-token" },
    data: { title: "Payments", severity: "critical", labels: { service: "payments", secret: "do-not-link" } },
  });
  expect(created.status()).toBe(201);
  const incident = await created.json() as { id: string };
  const discovery = await request.get(`${apiBase}/api/v1/incidents/${incident.id}/grafana/dashboards?q=Payments`, {
    headers: { Authorization: "Bearer dev-owner-token" },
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
    headers: { Authorization: "Bearer dev-secondary-token" },
  });
  const unauthenticated = await request.get(url);
  const oversized = await request.get(
    `${apiBase}/api/v1/incidents/${incident.id}/grafana/dashboards?q=${"x".repeat(101)}`,
    { headers: { Authorization: "Bearer dev-owner-token" } },
  );
  expect(crossWorkspace.status()).toBe(404);
  expect(unauthenticated.status()).toBe(401);
  expect(oversized.status()).toBe(422);
  await page.goto("/");
  const incidentRow = page.getByRole("listitem").filter({ hasText: "Payments" }).first();
  await incidentRow.getByRole("button", { name: "Grafana dashboards" }).click();
  const link = page.getByRole("link", { name: "Payments API" });
  await expect(link).toHaveAttribute(
    "href",
    "https://grafana.example.test/d/payments_42?var-service=payments",
  );
  await expect(page.getByRole("link", { name: "Internal only" })).toHaveCount(0);
});
