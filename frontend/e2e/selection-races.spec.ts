import { expect, Page, test } from "./fixtures";
import { createServer, IncomingMessage, Server, ServerResponse } from "node:http";
import { AddressInfo } from "node:net";

test("late detail, chat, citation, and event work cannot replace the selected investigation", async ({ page, workspace }) => {
  test.setTimeout(90_000);
  await page.goto("/");
  const first = await createInvestigation(page, `Selection race first ${Date.now()}`, workspace.ownerAuthorization);
  const second = await createInvestigation(page, `Selection race second ${Date.now()}`, workspace.ownerAuthorization);
  const firstEvents = await readEventIds(page, first.id, workspace.ownerAuthorization);
  const secondEvents = await readEventIds(page, second.id, workspace.ownerAuthorization);

  let releaseFirstDetail!: () => void;
  let detailPending!: () => void;
  const firstDetailGate = new Promise<void>((resolve) => { releaseFirstDetail = resolve; });
  const firstDetailStarted = new Promise<void>((resolve) => { detailPending = resolve; });
  let delayedFirstDetail = false;
  await page.route(`**/api/v1/investigations/${first.id}`, async (route) => {
    if (route.request().method() !== "GET" || delayedFirstDetail) {
      await route.fallback();
      return;
    }
    delayedFirstDetail = true;
    const response = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } }); // Preserve the real authorized API response; delay only delivery.
    detailPending();
    await firstDetailGate;
    await route.fulfill({ response });
  });

  await page.locator(".incident-row").filter({ hasText: first.title }).getByRole("button", { name: "Details" }).click();
  const firstHistory = page.locator(".history-row").filter({ hasText: first.id.slice(0, 8) });
  await expect(firstHistory).toBeVisible();
  await firstHistory.getByRole("button", { name: `Open investigation ${first.id.slice(0, 8)}` }).click();
  await firstDetailStarted;
  await openHistory(page, second.title, second.id);
  await expect(selectedInvestigationHeading(page, second.id)).toBeVisible();
  await expectEventIds(page, secondEvents);
  releaseFirstDetail();
  await expect(selectedInvestigationHeading(page, second.id)).toBeVisible();
  await expectEventIds(page, secondEvents);
  await page.unroute(`**/api/v1/investigations/${first.id}`);

  let releaseChat!: () => void;
  let chatPending!: () => void;
  const chatGate = new Promise<void>((resolve) => { releaseChat = resolve; });
  const chatStarted = new Promise<void>((resolve) => { chatPending = resolve; });
  await page.route(`**/api/v1/investigations/${second.id}/chat/turns`, async (route) => {
    const response = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } }); // Queue a genuine chat turn, but hold its real 202 response.
    chatPending();
    await chatGate;
    await route.fulfill({ response });
  });
  const staleChatText = `old selection question ${Date.now()}`;
  await page.getByLabel("Ask about this investigation").fill(staleChatText);
  await page.getByRole("button", { name: "Send" }).click();
  await chatStarted;
  await openHistory(page, first.title, first.id);
  await expect(selectedInvestigationHeading(page, first.id)).toBeVisible();
  await expectEventIds(page, firstEvents);
  releaseChat();
  await expect(selectedInvestigationHeading(page, first.id)).toBeVisible();
  await expect(page.locator(".investigation-panel")).not.toContainText(staleChatText);
  await expectEventIds(page, firstEvents);
  await page.unroute(`**/api/v1/investigations/${second.id}/chat/turns`);

  let releaseCitation!: () => void;
  let citationPending!: () => void;
  const citationGate = new Promise<void>((resolve) => { releaseCitation = resolve; });
  const citationStarted = new Promise<void>((resolve) => { citationPending = resolve; });
  let capturedCitation = false;
  await page.route(`**/api/v1/investigations/${first.id}/chat/evidence/*`, async (route) => {
    const response = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } }); // Actual workspace-scoped citation result.
    if (!capturedCitation) {
      capturedCitation = true;
      citationPending();
    }
    await citationGate;
    await route.fulfill({ response });
  });
  await page.getByLabel("Ask about this investigation").fill(`citation request ${Date.now()}`);
  await page.getByRole("button", { name: "Send" }).click();
  await citationStarted;
  await openHistory(page, second.title, second.id);
  await expect(selectedInvestigationHeading(page, second.id)).toBeVisible();
  await expectEventIds(page, secondEvents);
  releaseCitation();
  await expect(selectedInvestigationHeading(page, second.id)).toBeVisible();
  await expect(page.locator(".investigation-panel article[id^='evidence-']")).toHaveCount(0);
  await expectEventIds(page, secondEvents);
  await page.unroute(`**/api/v1/investigations/${first.id}/chat/evidence/*`);
});

test("cancels a held real SSE event when selection changes", async ({ page, workspace }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  const first = await createInvestigation(page, `Held SSE first ${Date.now()}`, workspace.ownerAuthorization);
  const second = await createInvestigation(page, `Held SSE second ${Date.now()}`, workspace.ownerAuthorization);
  const firstEvents = await readEventIds(page, first.id, workspace.ownerAuthorization);
  const secondEvents = await readEventIds(page, second.id, workspace.ownerAuthorization);
  const heldStream = await HeldEventStream.create(first.id);

  await page.route(`**/api/v1/investigations/${first.id}/events`, async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fallback({ url: heldStream.url, headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } });
  });

  try {
    await page.locator(".incident-row").filter({ hasText: first.title }).getByRole("button", { name: "Details" }).click();
    const firstHistory = page.locator(".history-row").filter({ hasText: first.id.slice(0, 8) });
    await expect(firstHistory).toBeVisible();
    await firstHistory.getByRole("button", { name: `Open investigation ${first.id.slice(0, 8)}` }).click();
    await expect(selectedInvestigationHeading(page, first.id)).toBeVisible();

    const captured = await heldStream.waitForEvent();
    expect(firstEvents).toContain(captured.id);
    expect(captured.frame).toContain(`id: ${captured.id}`);
    expect(captured.frame).toMatch(/^event: /m);
    expect(captured.frame).toMatch(/^data: /m);

    // The UI switches to B while A's genuine backend event is buffered by the test proxy.
    await openHistory(page, second.title, second.id);
    await expectEventIds(page, secondEvents);
    await heldStream.waitForCancellation();
    heldStream.release();
    const released = await heldStream.waitForRelease();
    expect(released.cancelled).toBe(true);
    expect(released.releasedAfterCancellation).toBe(true);
    expect(released.deliveredToCancelledClient).toBe(false);

    await expect(selectedInvestigationHeading(page, second.id)).toBeVisible();
    await expectEventIds(page, secondEvents);
    const eventText = await page.locator(".event-list").innerText();
    expect(eventText).not.toContain(first.title);
    const visibleIds = await page.locator(".event-list [data-event-id]").evaluateAll((rows) => rows.map((row) => Number(row.getAttribute("data-event-id"))));
    expect(visibleIds.some((id) => firstEvents.includes(id))).toBe(false);
  } finally {
    heldStream.release();
    await page.unroute(`**/api/v1/investigations/${first.id}/events`);
    await heldStream.close();
  }
});

async function createInvestigation(page: Page, title: string, authorization: string): Promise<{ title: string; id: string }> {
  await page.getByLabel("New incident").fill(title);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const row = page.locator(".incident-row").filter({ hasText: title });
  const acceptedRequest = page.waitForResponse(
    (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await row.getByRole("button", { name: "Investigate" }).click();
  const accepted = await acceptedRequest;
  const id = (await accepted.json()).id as string;
  await expect(selectedInvestigationHeading(page, id)).toBeVisible();
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 20_000 });
  await expect.poll(async () => page.evaluate(async ({ investigationId, authorization }) => {
    const response = await fetch(`http://api:8000/api/v1/investigations/${investigationId}`, { headers: { Authorization: authorization } });
    if (!response.ok) return "missing";
    return ((await response.json()) as { status: string }).status;
  }, { investigationId: id, authorization }), { timeout: 20_000 }).toBe("completed");
  return { title, id };
}

async function readEventIds(page: Page, id: string, authorization: string): Promise<number[]> {
  return page.evaluate(async ({ investigationId, authorization }) => {
    const controller = new AbortController();
    const response = await fetch(`http://api:8000/api/v1/investigations/${investigationId}/events`, {
      headers: { Authorization: authorization, "Last-Event-ID": "0" },
      signal: controller.signal,
    });
    if (!response.ok || !response.body) throw new Error(`event request failed: ${response.status}`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const ids: number[] = [];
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
        ids.push(Number(rawId));
        if (kind === "completed" || kind === "failed") {
          controller.abort();
          await reader.cancel().catch(() => undefined);
          return ids;
        }
      }
    }
    return ids;
  }, { investigationId: id, authorization });
}

async function openHistory(page: Page, incidentTitle: string, investigationId: string) {
  await page.locator(".incident-row").filter({ hasText: incidentTitle }).getByRole("button", { name: "Details" }).click();
  const history = page.locator(".history-row").filter({ hasText: investigationId.slice(0, 8) });
  await expect(history).toBeVisible();
  await history.getByRole("button", { name: `Open investigation ${investigationId.slice(0, 8)}` }).click();
  await expect(selectedInvestigationHeading(page, investigationId)).toBeVisible();
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 15_000 });
}

function selectedInvestigationHeading(page: Page, id: string) {
  return page.getByRole("heading", { name: `Investigation ${id.slice(0, 8)}` });
}

type CapturedEvent = { id: number; frame: string };

class HeldEventStream {
  private readonly server: Server;
  private readonly ready: Promise<CapturedEvent>;
  private readonly cancelledSignal: Promise<void>;
  private readonly releaseSignal: Promise<{ cancelled: boolean; releasedAfterCancellation: boolean; deliveredToCancelledClient: boolean }>;
  private resolveReady!: (event: CapturedEvent) => void;
  private rejectReady!: (error: Error) => void;
  private resolveCancelled!: () => void;
  private resolveRelease!: (result: { cancelled: boolean; releasedAfterCancellation: boolean; deliveredToCancelledClient: boolean }) => void;
  private releaseGate!: () => void;
  private captured: CapturedEvent | null = null;
  private cancelled = false;
  private released = false;
  private closed = false;
  private activeController: AbortController | null = null;
  private activeResponse: ServerResponse | null = null;
  url = "";

  private constructor(readonly investigationId: string) {
    this.ready = new Promise((resolve, reject) => { this.resolveReady = resolve; this.rejectReady = reject; });
    this.cancelledSignal = new Promise((resolve) => { this.resolveCancelled = resolve; });
    this.releaseSignal = new Promise((resolve) => { this.resolveRelease = resolve; });
    const gate = new Promise<void>((resolve) => { this.releaseGate = resolve; });
    this.server = createServer((request, response) => {
      void this.proxy(request, response, gate);
    });
  }

  static async create(investigationId: string): Promise<HeldEventStream> {
    const proxy = new HeldEventStream(investigationId);
    await new Promise<void>((resolve, reject) => {
      proxy.server.once("error", reject);
      proxy.server.listen(0, "0.0.0.0", resolve);
    });
    const address = proxy.server.address() as AddressInfo;
    proxy.url = `http://127.0.0.1:${address.port}/events`;
    return proxy;
  }

  async waitForEvent(): Promise<CapturedEvent> {
    return Promise.race([
      this.ready,
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("Timed out waiting for real backend SSE event")), 10_000)),
    ]);
  }

  async waitForCancellation(): Promise<void> {
    return Promise.race([
      this.cancelledSignal,
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("UI did not cancel the old SSE response")), 5_000)),
    ]);
  }

  release() {
    if (!this.released) {
      this.released = true;
      this.releaseGate();
    }
  }

  async waitForRelease() {
    return this.releaseSignal;
  }

  async close() {
    this.release();
    if (this.closed) return;
    this.closed = true;
    this.activeController?.abort();
    this.activeResponse?.destroy();
    await new Promise<void>((resolve) => this.server.close(() => resolve()));
  }

  private async proxy(request: IncomingMessage, response: ServerResponse, gate: Promise<void>) {
    const controller = new AbortController();
    this.activeController = controller;
    this.activeResponse = response;
    response.on("close", () => {
      if (!response.writableEnded) {
        this.cancelled = true;
        controller.abort();
        this.resolveCancelled();
      }
    });
    try {
      const rawAuthorization = request.headers.authorization;
      const rawCursor = request.headers["last-event-id"];
      const upstream = await fetch(`http://api:8000/api/v1/investigations/${this.investigationId}/events`, {
        headers: {
          Authorization: Array.isArray(rawAuthorization) ? rawAuthorization[0] ?? "" : rawAuthorization ?? "",
          "Last-Event-ID": Array.isArray(rawCursor) ? rawCursor[0] ?? "0" : rawCursor ?? "0",
        },
        signal: controller.signal,
      });
      response.writeHead(upstream.status, {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Authorization, Last-Event-ID",
        "Access-Control-Allow-Methods": "GET, OPTIONS",
        "Cache-Control": "no-cache",
        "Content-Type": "text/event-stream",
      });
      response.flushHeaders();
      if (!upstream.ok || !upstream.body) throw new Error(`Real SSE upstream failed (${upstream.status})`);
      const reader = upstream.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) throw new Error("Real SSE upstream ended before an event");
        buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        const frame = frames.find((candidate) => /^id: \d+$/m.test(candidate) && /^event: /m.test(candidate));
        if (!frame) continue;
        const id = Number(frame.match(/^id: (\d+)$/m)?.[1]);
        this.captured = { id, frame: `${frame}\n\n` };
        this.resolveReady(this.captured);
        await gate;
        const releasedAfterCancellation = this.released && this.cancelled;
        const deliveredToCancelledClient = !response.destroyed && !this.cancelled;
        if (deliveredToCancelledClient) {
          response.write(this.captured.frame);
          response.end();
        }
        this.resolveRelease({ cancelled: this.cancelled, releasedAfterCancellation, deliveredToCancelledClient });
        await reader.cancel().catch(() => undefined);
        return;
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        this.rejectReady(error as Error);
        if (!response.destroyed) response.destroy(error as Error);
      }
    }
  }
}

async function expectEventIds(page: Page, expected: number[]) {
  await expect.poll(() => page.locator(".event-list [data-event-id]").evaluateAll((rows) => rows.map((row) => Number(row.getAttribute("data-event-id"))))).toEqual(expected);
}
