# Test info

- Name: shows investigation detail loading and recovers from a failed history detail request
- Location: /app/frontend/e2e/investigations.spec.ts:3:1

# Error details

```
Error: Timed out 5000ms waiting for expect(locator).toBeVisible()

Locator: getByRole('status', { name: 'Loading investigation details…' })
Expected: visible
Received: <element(s) not found>
Call log:
  - expect.toBeVisible with timeout 5000ms
  - waiting for getByRole('status', { name: 'Loading investigation details…' })

    at /app/frontend/e2e/investigations.spec.ts:48:86
```

# Page snapshot

```yaml
- main:
  - paragraph: INCIDENTLENS · LOCAL DEMO MODE
  - heading "Incident operations" [level=1]
  - paragraph: Evidence-backed investigations. Demo telemetry is clearly labeled.
  - region "Incidents":
    - heading "Incidents" [level=2]
    - paragraph: Showing up to 100 most recent incidents in this workspace.
    - button "Refresh incidents"
    - text: New incident
    - textbox "New incident"
    - button "Create" [disabled]
    - text: Search incidents
    - searchbox "Search incidents"
    - text: Status
    - combobox "Status":
      - option "All statuses" [selected]
      - option "Open"
      - option "Resolved"
    - text: Severity
    - combobox "Severity":
      - option "All severities" [selected]
      - option "Info"
      - option "Warning"
      - option "Critical"
    - button "Clear filters"
    - list:
      - listitem:
        - strong: Detail retry journey 1796293314733
        - text: warning · open
        - button "Details"
        - button "Grafana dashboards"
        - button "Investigate"
        - button "Resolve"
      - listitem:
        - strong: Workspace filter journey 1796293312331
        - text: warning · resolved
        - button "Details"
        - button "Grafana dashboards"
        - button "Investigate"
      - listitem:
        - strong: Chat incident 1796293307146
        - text: warning · open
        - button "Details"
        - button "Grafana dashboards"
        - button "Investigate"
        - button "Resolve"
    - complementary "Detail retry journey 1796293314733":
      - paragraph: INCIDENT DETAIL
      - heading "Detail retry journey 1796293314733" [level=3]
      - button "Close details"
      - term: Status
      - definition: open
      - term: Severity
      - definition: warning
      - term: Created
      - definition:
        - time: 12/3/2026, 10:21:55 AM
      - term: Labels
      - definition: No labels
      - button "Resolve incident"
      - region "Investigation history":
        - heading "Investigation history" [level=4]
        - paragraph: Persisted investigations for this incident.
        - list:
          - listitem:
            - strong: completed
            - text: Started
            - time: 12/3/2026, 10:21:55 AM
            - text: Completed
            - time: 12/3/2026, 10:21:55 AM
            - text: 3 evidence tool calls
            - button "Open investigation f6a17f3c"
  - status: Loading investigation details…
```

# Test source

```ts
   1 | import { expect, test } from "@playwright/test";
   2 |
   3 | test("shows investigation detail loading and recovers from a failed history detail request", async ({ page }) => {
   4 |   test.setTimeout(60_000);
   5 |   const title = `Detail retry journey ${Date.now()}`;
   6 |   await page.goto("/");
   7 |   await page.getByLabel("New incident").fill(title);
   8 |   await page.getByRole("button", { name: "Create", exact: true }).click();
   9 |   const incident = page.getByRole("listitem").filter({ hasText: title });
   10 |   const acceptedRequest = page.waitForResponse(
   11 |     (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
   12 |   );
   13 |   await incident.getByRole("button", { name: "Investigate" }).click();
   14 |   const accepted = await acceptedRequest;
   15 |   expect(accepted.status()).toBe(202);
   16 |   const investigationId = (await accepted.json()).id as string;
   17 |   await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 20_000 });
   18 |
   19 |   await incident.getByRole("button", { name: "Details" }).click();
   20 |   const historyEntry = page.getByRole("listitem").filter({ hasText: investigationId.slice(0, 8) });
   21 |   await expect(historyEntry).toBeVisible();
   22 |
   23 |   let releaseDetail!: () => void;
   24 |   let detailStarted!: () => void;
   25 |   const detailGate = new Promise<void>((resolve) => { releaseDetail = resolve; });
   26 |   const started = new Promise<void>((resolve) => { detailStarted = resolve; });
   27 |   let failFirstDetailRequest = true;
   28 |   const detailUrl = `**/api/v1/investigations/${investigationId}`;
   29 |   await page.route(detailUrl, async (route) => {
   30 |     if (route.request().method() !== "GET" || !failFirstDetailRequest) {
   31 |       await route.continue();
   32 |       return;
   33 |     }
   34 |     failFirstDetailRequest = false;
   35 |     const actualResponse = await route.fetch(); // Reach the real Compose API before holding the response.
   36 |     detailStarted();
   37 |     await detailGate;
   38 |     await route.fulfill({
   39 |       response: actualResponse,
   40 |       status: 503,
   41 |       contentType: "application/json",
   42 |       body: JSON.stringify({ detail: "Deterministic one-request failure" }),
   43 |     });
   44 |   });
   45 |
   46 |   await historyEntry.getByRole("button", { name: `Open investigation ${investigationId.slice(0, 8)}` }).click();
   47 |   await started;
>  48 |   await expect(page.getByRole("status", { name: "Loading investigation details…" })).toBeVisible();
      |                                                                                      ^ Error: Timed out 5000ms waiting for expect(locator).toBeVisible()
   49 |   releaseDetail();
   50 |   const detailError = page.getByRole("alert").filter({ hasText: "Unable to load investigation details" });
   51 |   await expect(detailError).toBeVisible();
   52 |   await expect(detailError.getByRole("button", { name: "Retry investigation details" })).toBeEnabled();
   53 |
   54 |   await detailError.getByRole("button", { name: "Retry investigation details" }).click();
   55 |   await page.unroute(detailUrl);
   56 |   await expect(page.getByRole("heading", { name: `Investigation ${investigationId.slice(0, 8)}` })).toBeVisible();
   57 |   await expect(page.getByRole("heading", { name: "Finding" })).toBeVisible();
   58 |   await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 15_000 });
   59 |   await expect(page.getByRole("heading", { name: "Supporting evidence and provenance" })).toBeVisible();
   60 | });
   61 |
   62 | test("shows persisted investigation findings and replays missed SSE events after reconnect", async ({ page }) => {
   63 |   const title = `History and replay journey ${Date.now()}`;
   64 |   await page.goto("/");
   65 |   await page.getByLabel("New incident").fill(title);
   66 |   await page.getByRole("button", { name: "Create", exact: true }).click();
   67 |   const incident = page.getByRole("listitem").filter({ hasText: title });
   68 |   const acceptedRequest = page.waitForResponse(
   69 |     (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
   70 |   );
   71 |   await incident.getByRole("button", { name: "Investigate" }).click();
   72 |   const accepted = await acceptedRequest;
   73 |   expect(accepted.status()).toBe(202);
   74 |   const investigationId = (await accepted.json()).id as string;
   75 |
   76 |   // Read one real event from the Compose API, then close the HTTP stream deliberately.
   77 |   // This creates a deterministic cursor while the worker continues processing.
   78 |   const first = await page.evaluate(async (id) => {
   79 |     const controller = new AbortController();
   80 |     const response = await fetch(`http://api:8000/api/v1/investigations/${id}/events`, {
   81 |       headers: { Authorization: "Bearer dev-owner-token", "Last-Event-ID": "0" },
   82 |       signal: controller.signal,
   83 |     });
   84 |     if (!response.ok || !response.body) throw new Error(`SSE request failed: ${response.status}`);
   85 |     const reader = response.body.getReader();
   86 |     const decoder = new TextDecoder();
   87 |     let buffer = "";
   88 |     while (true) {
   89 |       const chunk = await reader.read();
   90 |       if (chunk.done) throw new Error("SSE stream ended before the first event");
   91 |       buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
   92 |       const frames = buffer.split("\n\n");
   93 |       buffer = frames.pop() ?? "";
   94 |       const frame = frames.find((candidate) => /^id: \d+$/m.test(candidate) && /^event: /m.test(candidate));
   95 |       if (!frame) continue;
   96 |       const eventId = Number(frame.match(/^id: (\d+)$/m)?.[1]);
   97 |       const kind = frame.match(/^event: (.*)$/m)?.[1] ?? "";
   98 |       controller.abort();
   99 |       await reader.cancel().catch(() => undefined);
  100 |       return { eventId, kind };
  101 |     }
  102 |   }, investigationId);
  103 |   expect(first.eventId).toBeGreaterThan(0);
  104 |
  105 |   await expect.poll(async () => page.evaluate(async (id) => {
  106 |     const response = await fetch(`http://api:8000/api/v1/investigations/${id}`, {
  107 |       headers: { Authorization: "Bearer dev-owner-token" },
  108 |     });
  109 |     if (!response.ok) return "unavailable";
  110 |     return ((await response.json()) as { status: string }).status;
  111 |   }, investigationId), { timeout: 20_000 }).toBe("completed");
  112 |
  113 |   const replay = await page.evaluate(async ({ id, cursor }) => {
  114 |     const controller = new AbortController();
  115 |     const response = await fetch(`http://api:8000/api/v1/investigations/${id}/events`, {
  116 |       headers: { Authorization: "Bearer dev-owner-token", "Last-Event-ID": String(cursor) },
  117 |       signal: controller.signal,
  118 |     });
  119 |     if (!response.ok || !response.body) throw new Error(`SSE replay failed: ${response.status}`);
  120 |     const reader = response.body.getReader();
  121 |     const decoder = new TextDecoder();
  122 |     let buffer = "";
  123 |     const events: { id: number; kind: string }[] = [];
  124 |     while (true) {
  125 |       const chunk = await reader.read();
  126 |       if (chunk.done) break;
  127 |       buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
  128 |       const frames = buffer.split("\n\n");
  129 |       buffer = frames.pop() ?? "";
  130 |       for (const frame of frames) {
  131 |         const rawId = frame.match(/^id: (\d+)$/m)?.[1];
  132 |         const kind = frame.match(/^event: (.*)$/m)?.[1];
  133 |         if (!rawId || !kind) continue;
  134 |         const event = { id: Number(rawId), kind };
  135 |         events.push(event);
  136 |         if (kind === "completed" || kind === "failed") {
  137 |           controller.abort();
  138 |           await reader.cancel().catch(() => undefined);
  139 |           return events;
  140 |         }
  141 |       }
  142 |     }
  143 |     return events;
  144 |   }, { id: investigationId, cursor: first.eventId });
  145 |   expect(replay.length).toBeGreaterThan(0);
  146 |   expect(replay.every((event) => event.id > first.eventId)).toBe(true);
  147 |   expect(replay.map((event) => event.id)).toEqual([...replay.map((event) => event.id)].sort((a, b) => a - b));
  148 |   expect(new Set(replay.map((event) => event.id)).size).toBe(replay.length);
```
