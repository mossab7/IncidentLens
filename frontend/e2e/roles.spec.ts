import { authenticate, expect, test } from "./fixtures";

const apiBase = process.env.TEST_API_URL ?? "http://api:8000";

test("viewer has workspace-scoped read access but no mutation controls", async ({ page, request, workspace }) => {
  const created = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: workspace.ownerAuthorization },
    data: { title: "Role regression incident", severity: "warning" },
  });
  expect(created.status()).toBe(201);
  const incidentRequestPromise = page.waitForRequest((browserRequest) => browserRequest.url().includes("/api/v1/incidents?limit=100"));
  await authenticate(page, workspace.viewerToken);
  const incidentRequest = await incidentRequestPromise;
  expect(incidentRequest.headers().authorization).toBe(workspace.viewerAuthorization);
  await page.setViewportSize({ width: 320, height: 900 });
  await expect(page.getByRole("status").filter({ hasText: `Workspace: ${workspace.ownerSlug} · Role: viewer` })).toBeVisible();
  await expect(page.getByLabel("New incident")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Investigate" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Resolve" })).toHaveCount(0);
  await expect(page.getByRole("form", { name: "Add a knowledge source" })).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Only workspace owners can add or replace runbooks." })).toBeVisible();
  await page.getByRole("button", { name: "Details" }).first().click();
  await expect(page.locator(".incident-detail")).toBeVisible();
  await expect(page.locator(".incident-detail").getByRole("button", { name: "Resolve incident" })).toHaveCount(0);

  const denied = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: workspace.viewerAuthorization, "X-Workspace-Role": "owner" },
    data: { title: "Forged role must be denied", role: "owner", workspace_id: "secondary" },
  });
  expect(denied.status()).toBe(403);
});

test("responder can operate incidents while knowledge changes remain owner-only", async ({ page, workspace }) => {
  const incidentRequestPromise = page.waitForRequest((browserRequest) => browserRequest.url().includes("/api/v1/incidents?limit=100"));
  await authenticate(page, workspace.responderToken);
  const incidentRequest = await incidentRequestPromise;
  expect(incidentRequest.headers().authorization).toBe(workspace.responderAuthorization);
  await page.setViewportSize({ width: 768, height: 900 });
  await expect(page.getByRole("status").filter({ hasText: `Workspace: ${workspace.ownerSlug} · Role: responder` })).toBeVisible();
  await expect(page.getByLabel("New incident")).toBeVisible();
  await expect(page.getByRole("button", { name: "Add a knowledge source" })).toHaveCount(0);
  await expect(page.getByText("Only workspace owners can add or replace runbooks.")).toBeVisible();
  await page.getByLabel("New incident").fill("Responder created incident");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByText("Responder created incident")).toBeVisible();
});

test("owner sees runbook management and role identity on mobile and desktop", async ({ page, workspace }) => {
  await authenticate(page, workspace.ownerToken);
  for (const width of [320, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByRole("status").filter({ hasText: `Workspace: ${workspace.ownerSlug} · Role: owner` })).toBeVisible();
    await expect(page.getByRole("form", { name: "Add a knowledge source" })).toBeVisible();
    expect(await page.locator("html").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(width);
  }
});
