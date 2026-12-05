import { authenticate, expect, test } from "./fixtures";

test("investigates, reconnects the stream, and resolves a real incident", async ({ page, workspace }) => {
  const title = `Browser checkout regression ${Date.now()}`;
  await authenticate(page, workspace.ownerToken);
  await expect(page.getByRole("heading", { name: "Incident operations" })).toBeVisible();
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: title });
  await expect(incident).toContainText("open");
  await incident.getByRole("button", { name: "Investigate" }).click();
  await expect(page.getByRole("heading", { name: /^Investigation [0-9a-f]{8}$/ })).toBeVisible();
  await expect(page.getByLabel("Investigation events")).toContainText("queued", { timeout: 15_000 });
  await page.getByRole("button", { name: "Reconnect event stream" }).click();
  await expect(page.getByLabel("Investigation events")).toContainText("queued", { timeout: 15_000 });
  await incident.getByRole("button", { name: "Resolve" }).click();
  await expect(incident).toContainText("resolved");
});
