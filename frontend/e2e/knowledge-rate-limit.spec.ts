import { expect, test } from "@playwright/test";

test("shows the real API response when an expensive knowledge search limit is reached", async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto("/");
  const token = "Bearer dev-owner-token";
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
});
