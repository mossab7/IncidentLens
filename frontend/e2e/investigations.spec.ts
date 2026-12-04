import { expect, test } from "./fixtures";

test("shows investigation detail loading and recovers from a failed history detail request", async ({ page, workspace }) => {
  test.setTimeout(60_000);
  const title = `Detail retry journey ${Date.now()}`;
  await page.goto("/");
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: title });
  const acceptedRequest = page.waitForResponse(
    (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  const accepted = await acceptedRequest;
  expect(accepted.status()).toBe(202);
  const investigationId = (await accepted.json()).id as string;
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 20_000 });

  await incident.getByRole("button", { name: "Details" }).click();
  const historyEntry = page.getByRole("listitem").filter({ hasText: investigationId.slice(0, 8) });
  await expect(historyEntry).toBeVisible();

  let releaseDetail!: () => void;
  let detailStarted!: () => void;
  const detailGate = new Promise<void>((resolve) => { releaseDetail = resolve; });
  const started = new Promise<void>((resolve) => { detailStarted = resolve; });
  let failFirstDetailRequest = true;
  const detailUrl = `**/api/v1/investigations/${investigationId}`;
  await page.route(detailUrl, async (route) => {
    if (route.request().method() !== "GET" || !failFirstDetailRequest) {
      await route.fallback();
      return;
    }
    failFirstDetailRequest = false;
    const actualResponse = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } }); // Reach the real Compose API before holding the response.
    detailStarted();
    await detailGate;
    await route.fulfill({
      response: actualResponse,
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Deterministic one-request failure" }),
    });
  });

  await historyEntry.getByRole("button", { name: `Open investigation ${investigationId.slice(0, 8)}` }).click();
  await started;
  await expect(page.getByRole("status").filter({ hasText: "Loading investigation details…" })).toBeVisible();
  releaseDetail();
  const detailError = page.getByRole("alert").filter({ hasText: "Unable to load investigation details" });
  await expect(detailError).toBeVisible();
  await expect(detailError.getByRole("button", { name: "Retry investigation details" })).toBeEnabled();

  await detailError.getByRole("button", { name: "Retry investigation details" }).click();
  await page.unroute(detailUrl);
  await expect(page.getByRole("heading", { name: `Investigation ${investigationId.slice(0, 8)}` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Finding" })).toBeVisible();
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Supporting evidence and provenance" })).toBeVisible();
});

test("shows persisted investigation findings and replays missed SSE events after reconnect", async ({ page, workspace }) => {
  const title = `History and replay journey ${Date.now()}`;
  await page.goto("/");
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: title });
  const acceptedRequest = page.waitForResponse(
    (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  const accepted = await acceptedRequest;
  expect(accepted.status()).toBe(202);
  const investigationId = (await accepted.json()).id as string;

  // Read one real event from the Compose API, then close the HTTP stream deliberately.
  // This creates a deterministic cursor while the worker continues processing.
  const first = await page.evaluate(async ({ id, authorization }) => {
    const controller = new AbortController();
    const response = await fetch(`http://api:8000/api/v1/investigations/${id}/events`, {
      headers: { Authorization: authorization, "Last-Event-ID": "0" },
      signal: controller.signal,
    });
    if (!response.ok || !response.body) throw new Error(`SSE request failed: ${response.status}`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) throw new Error("SSE stream ended before the first event");
      buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      const frame = frames.find((candidate) => /^id: \d+$/m.test(candidate) && /^event: /m.test(candidate));
      if (!frame) continue;
      const eventId = Number(frame.match(/^id: (\d+)$/m)?.[1]);
      const kind = frame.match(/^event: (.*)$/m)?.[1] ?? "";
      controller.abort();
      await reader.cancel().catch(() => undefined);
      return { eventId, kind };
    }
  }, { id: investigationId, authorization: workspace.ownerAuthorization });
  expect(first.eventId).toBeGreaterThan(0);

  await expect.poll(async () => page.evaluate(async ({ id, authorization }) => {
    const response = await fetch(`http://api:8000/api/v1/investigations/${id}`, {
      headers: { Authorization: authorization },
    });
    if (!response.ok) return "unavailable";
    return ((await response.json()) as { status: string }).status;
  }, { id: investigationId, authorization: workspace.ownerAuthorization }), { timeout: 20_000 }).toBe("completed");

  const replay = await page.evaluate(async ({ id, cursor, authorization }) => {
    const controller = new AbortController();
    const response = await fetch(`http://api:8000/api/v1/investigations/${id}/events`, {
      headers: { Authorization: authorization, "Last-Event-ID": String(cursor) },
      signal: controller.signal,
    });
    if (!response.ok || !response.body) throw new Error(`SSE replay failed: ${response.status}`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const events: { id: number; kind: string }[] = [];
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const rawId = frame.match(/^id: (\d+)$/m)?.[1];
        const kind = frame.match(/^event: (.*)$/m)?.[1];
        if (!rawId || !kind) continue;
        const event = { id: Number(rawId), kind };
        events.push(event);
        if (kind === "completed" || kind === "failed") {
          controller.abort();
          await reader.cancel().catch(() => undefined);
          return events;
        }
      }
    }
    return events;
  }, { id: investigationId, cursor: first.eventId, authorization: workspace.ownerAuthorization });
  expect(replay.length).toBeGreaterThan(0);
  expect(replay.every((event) => event.id > first.eventId)).toBe(true);
  expect(replay.map((event) => event.id)).toEqual([...replay.map((event) => event.id)].sort((a, b) => a - b));
  expect(new Set(replay.map((event) => event.id)).size).toBe(replay.length);
  expect(replay.map((event) => event.kind)).toContain("completed");

  await page.getByRole("button", { name: "Pause live updates" }).click();
  const uiReconnect = page.waitForRequest((request) => request.url().includes(`/api/v1/investigations/${investigationId}/events`) && Boolean(request.headers()["last-event-id"]));
  await page.getByRole("button", { name: "Reconnect event stream" }).click();
  const reconnectRequest = await uiReconnect;
  expect(Number(reconnectRequest.headers()["last-event-id"])).toBeGreaterThan(0);

  await expect(page.getByRole("heading", { name: "Investigation history" })).toBeVisible();
  const historyEntry = page.getByRole("listitem").filter({ hasText: investigationId.slice(0, 8) });
  await expect(historyEntry).toContainText("completed");
  await historyEntry.getByRole("button", { name: `Open investigation ${investigationId.slice(0, 8)}` }).click();
  await expect(page.getByRole("heading", { name: `Investigation ${investigationId.slice(0, 8)}` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Finding" })).toBeVisible();
  await expect(page.getByText("Insufficient evidence to confirm a root cause.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Supporting evidence and provenance" })).toBeVisible();
  const evidenceCards = page.locator(".evidence-card");
  await expect(evidenceCards.first()).toBeVisible();
  await expect(evidenceCards.first().locator("dt", { hasText: "Provenance" })).toBeVisible();
  const citation = page.locator(".evidence-links button").first();
  await expect(citation).toBeVisible();
  const citationPrefix = (await citation.innerText()).match(/Evidence ([0-9a-f]{8})/i)?.[1];
  if (!citationPrefix) throw new Error("Evidence citation did not expose its ID prefix");
  const evidenceIds = await evidenceCards.evaluateAll((cards) => cards.map((card) => {
    const idRow = Array.from(card.querySelectorAll("dl div")).find(
      (row) => row.querySelector("dt")?.textContent?.trim() === "Evidence ID",
    );
    return idRow?.querySelector("dd")?.textContent?.trim();
  }));
  const citedEvidenceId = evidenceIds.find((id) => id?.startsWith(citationPrefix));
  if (!citedEvidenceId) throw new Error(`No evidence card matched citation ${citationPrefix}`);
  const citedEvidence = page.locator(`[id="finding-evidence-${citedEvidenceId}"]`);
  await expect(citedEvidence).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 600 });
  await citation.scrollIntoViewIfNeeded();
  await expect(citation).toBeInViewport();
  await expect(citedEvidence).not.toBeInViewport();
  await citation.click();
  await expect(citedEvidence).toBeInViewport({ timeout: 5_000 });
});
