import { authenticate, expect, test } from "./fixtures";

test("shows the real API response when an expensive knowledge search limit is reached", async ({ page, workspace }) => {
  test.setTimeout(90_000);
  await authenticate(page, workspace.ownerToken);
  const token = workspace.ownerAuthorization;
  let responseStatus: number | null = null;
  // Keep the real HTTP quota exercise deterministic across minute-window boundaries.
  // If the window rolls between API seeding and the UI request, seed the new window too.
  for (let windowAttempt = 1; windowAttempt <= 3 && responseStatus !== 429; windowAttempt += 1) {
    for (let request = 1; request <= 20; request += 1) {
      const seeded = await page.request.get("http://api:8000/api/v1/knowledge/search?q=rate-limit-seed&top_k=5", {
        headers: { Authorization: token },
      });
      if (seeded.status() === 429) break;
      expect(seeded.status(), `seed expensive request ${request} in window attempt ${windowAttempt}`).toBe(200);
    }

    const query = `ui-rate-limit-${Date.now()}-${windowAttempt}`;
    await page.getByLabel("Search runbooks and knowledge").fill(query);
    const limitedResponsePromise = page.waitForResponse(
      (candidate) => candidate.request().method() === "GET" && candidate.url().includes(encodeURIComponent(query)),
    );
    await page.getByRole("button", { name: "Search knowledge" }).click();
    const response = await limitedResponsePromise;
    responseStatus = response.status();
    if (responseStatus !== 429) expect(responseStatus, `UI search attempt ${windowAttempt}`).toBe(200);
  }
  expect(responseStatus).toBe(429);
  await expect(page.getByRole("alert")).toContainText("This workspace has reached its request limit.");

  const secondaryWorkspaceRequest = await page.request.get(
    "http://api:8000/api/v1/knowledge/search?q=rate-limit-secondary-isolation&top_k=5",
    { headers: { Authorization: workspace.secondaryAuthorization } },
  );
  expect(secondaryWorkspaceRequest.status()).toBe(200);
});
