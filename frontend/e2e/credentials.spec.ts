import { authenticate, connectCredential, expect, test } from "./fixtures";
import { HeldEventStream } from "./held-event-stream";

const apiBase = process.env.TEST_API_URL ?? "http://api:8000";

async function expectCredentialAbsent(page: import("@playwright/test").Page, token: string) {
  expect(page.url()).not.toContain(token);
  const stored = await page.evaluate(() => JSON.stringify({
    local: Object.entries(localStorage),
    session: Object.entries(sessionStorage),
  }));
  expect(stored).not.toContain(token);
}

test("requires a valid masked credential before workspace requests and keeps it out of page state", async ({ page, workspace }) => {
  const apiRequests: { path: string; authorization: string | undefined }[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/v1/")) {
      apiRequests.push({ path: url.pathname, authorization: request.headers().authorization });
    }
  });

  await page.goto("/");
  const credential = page.getByLabel("Bearer credential");
  await expect(credential).toHaveAttribute("type", "password");
  await expect(page.getByRole("button", { name: "Connect" })).toBeDisabled();
  expect(apiRequests).toEqual([]);

  const invalidToken = `invalid-credential-${Date.now()}`;
  await credential.fill(invalidToken);
  const invalidSessionPromise = page.waitForResponse((response) => response.url().endsWith("/api/v1/session"));
  await page.getByRole("button", { name: "Connect" }).click();
  const invalidSession = await invalidSessionPromise;
  expect(invalidSession.status()).toBe(401);
  await expect(page.getByRole("alert")).toContainText("Unable to verify bearer credential");
  await expect(page.getByRole("alert")).not.toContainText(invalidToken);
  expect(apiRequests.map((request) => request.path)).toEqual(["/api/v1/session"]);
  await expectCredentialAbsent(page, invalidToken);

  await connectCredential(page, workspace.ownerToken);
  await expect(page.getByRole("status").filter({ hasText: `Workspace: ${workspace.ownerSlug} · Role: owner` })).toBeVisible();
  await expect.poll(() => apiRequests.some((request) => request.path === "/api/v1/incidents" && request.authorization === workspace.ownerAuthorization)).toBe(true);
  expect(apiRequests.filter((request) => request.path !== "/api/v1/session").every((request) => request.authorization === workspace.ownerAuthorization)).toBe(true);
  await expectCredentialAbsent(page, workspace.ownerToken);
  await expect(page.getByLabel("Bearer credential")).toHaveCount(0);

  await page.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Workspace:" })).toHaveCount(0);
  await expectCredentialAbsent(page, workspace.ownerToken);
  const requestsBeforeReload = apiRequests.length;
  await page.reload();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  expect(apiRequests).toHaveLength(requestsBeforeReload);
});

test("a real API 401 clears the active credential and workspace view", async ({ page, workspace }) => {
  let upstreamStatus: number | null = null;
  await page.route("**/api/v1/incidents?limit=100", async (route) => {
    const response = await route.fetch({
      headers: { ...route.request().headers(), authorization: "Bearer expired-e2e-credential" },
    });
    upstreamStatus = response.status();
    await route.fulfill({ response });
  });

  await authenticate(page, workspace.ownerToken);
  await expect.poll(() => upstreamStatus).toBe(401);
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("credential is no longer valid");
  await expect(page.getByRole("status").filter({ hasText: "Workspace:" })).toHaveCount(0);
  await expect(page.getByRole("alert")).not.toContainText(workspace.ownerToken);
  await expectCredentialAbsent(page, workspace.ownerToken);
});

test("a real SSE 401 clears the active credential and prior workspace data", async ({ page, workspace }) => {
  let upstreamStatus: number | null = null;
  await authenticate(page, workspace.ownerToken);
  const title = `SSE credential expiry ${Date.now()}`;
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: title });
  await expect(incident).toBeVisible();
  await page.route("**/api/v1/investigations/*/events", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch({
      headers: { ...route.request().headers(), authorization: "Bearer expired-sse-e2e-credential" },
    });
    upstreamStatus = response.status();
    await route.fulfill({ response });
  });
  const outgoingEventRequestPromise = page.waitForRequest((browserRequest) =>
    browserRequest.method() === "GET" && browserRequest.url().includes("/api/v1/investigations/") && browserRequest.url().endsWith("/events"),
  );
  const acceptedInvestigationPromise = page.waitForResponse((response) =>
    response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  expect((await acceptedInvestigationPromise).status()).toBe(202);
  const outgoingEventRequest = await outgoingEventRequestPromise;
  expect(outgoingEventRequest.headers().authorization).toBe(workspace.ownerAuthorization);
  await expect.poll(() => upstreamStatus).toBe(401);
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("credential is no longer valid");
  await expect(page.getByRole("status").filter({ hasText: "Workspace:" })).toHaveCount(0);
  await expect(page.getByRole("listitem").filter({ hasText: title })).toHaveCount(0);
  await expect(page.getByLabel("Investigation events")).toHaveCount(0);
  await expect(page.getByRole("alert")).not.toContainText(workspace.ownerToken);
  await expectCredentialAbsent(page, workspace.ownerToken);
});

test("switching workspaces aborts old API and SSE delivery before stale tenant data can render", async ({ page, request, workspace }) => {
  test.setTimeout(90_000);
  const ownerMarker = `credential-owner-${Date.now()}`;
  const secondaryMarker = `credential-secondary-${Date.now()}`;
  const ownerIncident = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: workspace.ownerAuthorization },
    data: { title: ownerMarker, severity: "warning" },
  });
  const secondaryIncident = await request.post(`${apiBase}/api/v1/incidents`, {
    headers: { Authorization: workspace.secondaryAuthorization },
    data: { title: secondaryMarker, severity: "warning" },
  });
  expect(ownerIncident.status()).toBe(201);
  expect(secondaryIncident.status()).toBe(201);

  let listCount = 0;
  let releaseApi!: () => void;
  let apiHeld!: () => void;
  const apiGate = new Promise<void>((resolve) => { releaseApi = resolve; });
  const apiIsHeld = new Promise<void>((resolve) => { apiHeld = resolve; });
  await page.route("**/api/v1/incidents?limit=100", async (route) => {
    listCount += 1;
    const response = await route.fetch();
    if (listCount === 2) {
      apiHeld();
      await apiGate;
      try { await route.fulfill({ response }); } catch { /* The old credential's request is aborted on switch. */ }
      return;
    }
    await route.fulfill({ response });
  });

  let heldStream: HeldEventStream | null = null;
  let streamAuthorization: string | undefined;
  let markStreamReady!: () => void;
  const streamIsReady = new Promise<void>((resolve) => { markStreamReady = resolve; });
  await page.route("**/api/v1/investigations/*/events", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const segments = new URL(route.request().url()).pathname.split("/");
    const investigationId = segments[segments.length - 2];
    if (!investigationId) throw new Error("Could not identify investigation event stream");
    heldStream = await HeldEventStream.create(investigationId);
    streamAuthorization = route.request().headers().authorization;
    markStreamReady();
    await route.fallback({ url: heldStream.url });
  });

  try {
    await authenticate(page, workspace.ownerToken);
    await expect(page.getByRole("listitem").filter({ hasText: ownerMarker })).toBeVisible();
    const eventRequestPromise = page.waitForRequest((browserRequest) =>
      browserRequest.method() === "GET" && browserRequest.url().includes("/api/v1/investigations/") && browserRequest.url().endsWith("/events"),
    );
    const acceptedInvestigationPromise = page.waitForResponse((response) =>
      response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
    );
    await page.getByRole("listitem").filter({ hasText: ownerMarker }).getByRole("button", { name: "Investigate" }).click();
    const acceptedInvestigation = await acceptedInvestigationPromise;
    expect(acceptedInvestigation.status()).toBe(202);
    const eventRequest = await eventRequestPromise;
    expect(eventRequest.headers().authorization).toBe(workspace.ownerAuthorization);
    await streamIsReady;
    const heldEvent = await heldStream!.waitForEvent();
    expect(heldEvent.id).toBeGreaterThan(0);
    expect(streamAuthorization).toBe(workspace.ownerAuthorization);
    expect(heldStream!.authorization).toBe(workspace.ownerAuthorization);

    const heldApiRequestPromise = page.waitForRequest((browserRequest) =>
      browserRequest.method() === "GET" && browserRequest.url().includes("/api/v1/incidents?limit=100"),
    );
    await page.getByRole("button", { name: "Refresh incidents" }).click();
    const heldApiRequest = await heldApiRequestPromise;
    expect(heldApiRequest.headers().authorization).toBe(workspace.ownerAuthorization);
    await apiIsHeld;
    await page.getByRole("button", { name: "Disconnect" }).click();
    await heldStream!.waitForCancellation();
    await connectCredential(page, workspace.secondaryToken);
    await expect(page.getByRole("status").filter({ hasText: `Workspace: ${workspace.secondarySlug} · Role: owner` })).toBeVisible();
    await expect(page.getByRole("listitem").filter({ hasText: secondaryMarker })).toBeVisible();
    await expect(page.getByRole("listitem").filter({ hasText: ownerMarker })).toHaveCount(0);
    await expect(page.getByLabel("Investigation events")).toHaveCount(0);

    releaseApi();
    heldStream!.release();
    await heldStream!.waitForRelease();
    await expect(page.getByRole("listitem").filter({ hasText: ownerMarker })).toHaveCount(0);
    await expect(page.getByRole("listitem").filter({ hasText: secondaryMarker })).toBeVisible();
    await expect(page.getByLabel("Investigation events")).toHaveCount(0);
    await expectCredentialAbsent(page, workspace.secondaryToken);
  } finally {
    releaseApi();
    heldStream?.release();
    await heldStream?.close();
  }
});
