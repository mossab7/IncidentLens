import { expect, test } from "@playwright/test";

test("streams, reconnects, and renders authorized investigation citations", async ({ page }) => {
  const evidenceMarker = `chat-evidence-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const runbookTitle = `Chat runbook ${evidenceMarker}`;
  const title = `Chat incident ${evidenceMarker}`;
  await page.goto("/");
  await page.getByLabel("Source title").fill(runbookTitle);
  await page.getByLabel("Runbook content").fill(
    `# ${evidenceMarker}\n\nFor incident ${evidenceMarker}, verify the worker queue and database readiness before restarting the worker. This unique evidence must support the chat citation.`,
  );
  await page.getByLabel("Source URI (optional)").fill(`https://runbooks.example.test/${evidenceMarker}`);
  const sourceCreated = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await page.getByRole("button", { name: "Add runbook" }).click();
  const sourceResponse = await sourceCreated;
  expect(sourceResponse.status()).toBe(201);
  await expect(page.getByRole("status").filter({ hasText: "Source indexed" })).toContainText(evidenceMarker);

  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: title });
  const investigationCreated = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  const investigationResponse = await investigationCreated;
  const investigationId = (await investigationResponse.json()).id as string;
  await expect(page.getByRole("heading", { name: /^Investigation [0-9a-f]{8}$/ })).toBeVisible();
  await expect(page.getByLabel("Investigation events")).toContainText("completed", {
    timeout: 20_000,
  });
  await page.getByLabel("Ask about this investigation").fill("What supports the finding?");
  const turnAccepted = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      /\/api\/v1\/investigations\/[^/]+\/chat\/turns$/.test(response.url()),
  );
  await page.getByRole("button", { name: "Send" }).click();
  const turnResponse = await turnAccepted;
  expect(turnResponse.status()).toBe(202);
  const assistant = page.locator("article[data-role='assistant']").last();
  // Unvalidated provider text stays private until citation validation succeeds;
  // reconnect from the queued cursor while generation is still in progress.
  await expect(assistant.locator("small")).toContainText("queued", { timeout: 5_000 });
  const resumedRequest = page.waitForRequest((request) => {
    const headers = request.headers();
    return request.url().includes("/chat/turns/") && Boolean(headers["last-event-id"]);
  });
  await page.getByRole("button", { name: "Reconnect chat" }).click();
  const replayRequest = await resumedRequest;
  expect(Number(replayRequest.headers()["last-event-id"])).toBeGreaterThan(0);
  await expect(assistant).toContainText("Finding:", { timeout: 20_000 });
  const citation = assistant.getByRole("link", { name: /Evidence/ }).first();
  await expect(citation).toBeVisible();
  const target = await citation.getAttribute("href");
  expect(target).toMatch(/^#evidence-/);
  const evidenceDetail = page.locator(target!);
  await expect(evidenceDetail).toContainText(/query_metrics|query_logs|search_knowledge/);
  await expect(evidenceDetail.locator("pre")).toContainText(evidenceMarker);
  const crossWorkspace = await page.evaluate(async (id) => {
    const response = await fetch(`http://api:8000/api/v1/investigations/${id}`, {
      headers: { Authorization: "Bearer dev-secondary-token" },
    });
    return response.status;
  }, investigationId);
  expect(crossWorkspace).toBe(404);
});
