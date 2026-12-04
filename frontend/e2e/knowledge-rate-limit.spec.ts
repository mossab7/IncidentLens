import { expect, test } from "./fixtures";

test("shows the real API response when an expensive knowledge search limit is reached", async ({ page, workspace }) => {
  test.setTimeout(90_000);
  await page.goto("/");
  const token = workspace.ownerAuthorization;
  for (let request = 1; request <= 20; request += 1) {
    const response = await page.request.get("http://api:8000/api/v1/knowledge/search?q=rate-limit-seed&top_k=5", {
      headers: { Authorization: token },
    });
    expect(response.status(), `seed expensive request ${request}`).toBe(200);
  }

  const query = `ui-rate-limit-${Date.now()}`;
  await page.getByLabel("Search runbooks and knowledge").fill(query);
  const limitedResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes(encodeURIComponent(query)),
  );
  await page.getByRole("button", { name: "Search knowledge" }).click();
  const response = await limitedResponsePromise;
  expect(response.status()).toBe(429);
  await expect(page.getByRole("alert")).toContainText("This workspace has reached its request limit.");

  const secondaryWorkspaceRequest = await page.request.get(
    "http://api:8000/api/v1/knowledge/search?q=rate-limit-secondary-isolation&top_k=5",
    { headers: { Authorization: workspace.secondaryAuthorization } },
  );
  expect(secondaryWorkspaceRequest.status()).toBe(200);
});
