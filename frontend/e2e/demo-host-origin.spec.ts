import { expect, test } from "@playwright/test";

const frontendUrl = process.env.DEMO_HOST_FRONTEND_URL ?? "";
const apiUrl = process.env.DEMO_HOST_API_URL ?? "";
const userToken = process.env.DEMO_WORKSPACE_TOKEN ?? "dev-owner-token";

test("@demo printed host URL uses exact CORS origin for real API and incident details", async ({ page, browser, request }) => {
  test.setTimeout(60_000);
  expect(frontendUrl).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
  expect(apiUrl).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
  const expectedOrigin = new URL(frontendUrl).origin;
  // Chromium performs this OPTIONS preflight internally; Playwright does not
  // surface it as a Page response event. Verify the real HTTP preflight
  // directly, then verify the browser's actual GET and returned CORS header.
  const preflight = await request.fetch(`${apiUrl}/api/v1/incidents?limit=100`, {
    method: "OPTIONS",
    headers: {
      Origin: expectedOrigin,
      "Access-Control-Request-Method": "GET",
      "Access-Control-Request-Headers": "authorization",
    },
  });
  expect(preflight.status()).toBe(200);
  expect(preflight.headers()["access-control-allow-origin"]).toBe(expectedOrigin);

  const incidentsPromise = page.waitForResponse((response) =>
    response.request().method() === "GET" && response.url().includes("/api/v1/incidents?limit=100"),
  );

  await page.goto(frontendUrl, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Bearer credential").fill(userToken);
  await page.getByRole("button", { name: "Connect" }).click();

  const incidents = await incidentsPromise;
  expect(incidents.status()).toBe(200);
  expect(incidents.headers()["access-control-allow-origin"]).toBe(expectedOrigin);
  await expect(page.locator(".workspace-identity")).toContainText("Workspace: demo");

  const incident = page.getByRole("listitem").filter({ hasText: "Checkout API 5xx spike" });
  await expect(incident).toBeVisible();
  await incident.getByRole("button", { name: "Details" }).click();
  await expect(page.getByRole("heading", { name: "Checkout API 5xx spike" })).toBeVisible();

  // A deliberately stale loopback origin is intercepted locally, so this
  // negative probe never depends on a free or listening port.
  const staleOrigin = "http://127.0.0.1:1";
  const mismatchPage = await browser.newPage();
  await mismatchPage.route(`${staleOrigin}/**`, (route) =>
    route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><title>origin probe</title>" }),
  );
  await mismatchPage.goto(staleOrigin);
  expect(await mismatchPage.evaluate(() => location.origin)).toBe(staleOrigin);
  const blocked = await mismatchPage.evaluate(async ({ apiBase, token }) => {
    try {
      await fetch(`${apiBase}/api/v1/incidents?limit=1`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      return false;
    } catch {
      return true;
    }
  }, { apiBase: apiUrl, token: userToken });
  expect(blocked).toBe(true);

  const stalePreflight = await request.fetch(`${apiUrl}/api/v1/incidents?limit=1`, {
    method: "OPTIONS",
    headers: {
      Origin: staleOrigin,
      "Access-Control-Request-Method": "GET",
      "Access-Control-Request-Headers": "authorization",
    },
  });
  expect(stalePreflight.status()).toBe(400);
  expect(stalePreflight.headers()["access-control-allow-origin"]).toBeUndefined();
  await mismatchPage.close();
});
