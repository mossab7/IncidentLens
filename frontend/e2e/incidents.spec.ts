import { authenticate, expect, test } from "./fixtures";

test("creates, filters, opens, resolves, and reloads a persisted incident", async ({ page, workspace }) => {
  const title = `Workspace filter journey ${Date.now()}`;
  await authenticate(page, workspace.ownerToken);
  await expect(page.getByText("INCIDENTLENS · LOCAL DEMO MODE")).toBeVisible();
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();

  const incident = page.getByRole("listitem").filter({ hasText: title });
  await expect(incident).toContainText("warning · open");
  await page.getByLabel("Search incidents").fill(title);
  await page.getByLabel("Status", { exact: true }).selectOption("open");
  await page.getByLabel("Severity", { exact: true }).selectOption("warning");
  await expect(incident).toBeVisible();
  await page.getByLabel("Search incidents").fill("no matching incident title");
  await expect(page.locator("p.empty[role='status']")).toContainText("No incidents match these filters");
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByLabel("Search incidents")).toHaveValue("");
  await expect(page.getByLabel("Status", { exact: true })).toHaveValue("all");
  await expect(page.getByLabel("Severity", { exact: true })).toHaveValue("all");
  await page.getByLabel("Search incidents").fill(title);
  await page.getByLabel("Status", { exact: true }).selectOption("open");
  await page.getByLabel("Severity", { exact: true }).selectOption("warning");
  await expect(incident).toBeVisible();

  await incident.getByRole("button", { name: "Details" }).click();
  const detail = page.getByRole("complementary", { name: title });
  await expect(detail.getByRole("heading", { name: title })).toBeVisible();
  await expect(detail).toContainText("open");
  await expect(detail).toContainText("warning");
  await expect(detail).toContainText("No labels");
  await expect(detail.locator("time")).toHaveAttribute("datetime", /\d{4}-\d{2}-\d{2}T/);

  await detail.getByRole("button", { name: "Resolve incident" }).click();
  await expect(detail).toContainText("resolved");
  await expect(detail.getByRole("button", { name: "Resolve incident" })).toHaveCount(0);
  await page.getByLabel("Status", { exact: true }).selectOption("resolved");
  await expect(incident).toContainText("resolved");
  await page.getByRole("button", { name: "Refresh incidents" }).click();
  await expect(incident).toContainText("resolved");

  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    const sizes = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      content: document.documentElement.scrollWidth,
    }));
    expect(sizes.content, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(sizes.viewport);
  }

  await page.reload();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await authenticate(page, workspace.ownerToken);
  await page.getByLabel("Search incidents").fill(title);
  await page.getByLabel("Status", { exact: true }).selectOption("resolved");
  const reloadedIncident = page.getByRole("listitem").filter({ hasText: title });
  await expect(reloadedIncident).toContainText("resolved");
  await reloadedIncident.getByRole("button", { name: "Details" }).click();
  await expect(page.getByRole("complementary", { name: title })).toContainText("resolved");
});
