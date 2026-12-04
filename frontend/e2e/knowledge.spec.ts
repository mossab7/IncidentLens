import { expect, test } from "./fixtures";

function unique(label: string): string {
  return `${label}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

test("ingests a workspace runbook through the API and searches its persisted chunks", async ({ page, workspace }) => {
  test.setTimeout(90_000);
  const marker = unique("knowledge-marker");
  const title = `Runbook ${marker}`;
  const content = `# Recovery guide\n\nFor ${marker}, restart the worker only after checking the queue depth and database readiness. The literal example is &lt;script&gt;alert('safe')&lt;/script&gt;.`;
  let postCount = 0;
  let releasePost!: () => void;
  let postStarted!: () => void;
  const postGate = new Promise<void>((resolve) => { releasePost = resolve; });
  const started = new Promise<void>((resolve) => { postStarted = resolve; });

  await page.route("**/api/v1/knowledge/sources", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    postCount += 1;
    const actualResponse = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } });
    postStarted();
    await postGate;
    await route.fulfill({ response: actualResponse });
  });

  await page.goto("/");
  await page.keyboard.press("Tab");
  const lightTheme = page.getByRole("button", { name: "Light", exact: true });
  const darkTheme = page.getByRole("button", { name: "Dark", exact: true });
  await expect(lightTheme).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(lightTheme).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");
  await page.keyboard.press("Tab");
  await expect(darkTheme).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Incidents" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(darkTheme).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(lightTheme).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(darkTheme).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Incidents" })).toBeFocused();
  await page.keyboard.press("Tab");
  const knowledgeLink = page.getByRole("link", { name: "Knowledge and runbooks" });
  await expect(knowledgeLink).toBeFocused();
  expect(await knowledgeLink.evaluate((element) => getComputedStyle(element).outlineWidth)).toBe("3px");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#knowledge-heading$/);
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");
  const initialScriptCount = await page.locator("script").count();
  await page.getByRole("link", { name: "Knowledge and runbooks" }).click();
  const emptyQuery = `empty-${marker}`;
  const emptyResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes(encodeURIComponent(emptyQuery)),
  );
  await page.getByLabel("Search runbooks and knowledge").fill(emptyQuery);
  await page.getByRole("button", { name: "Search knowledge" }).click();
  const emptyResponse = await emptyResponsePromise;
  expect(emptyResponse.status()).toBe(200);
  expect(await emptyResponse.json()).toEqual([]);
  await expect(page.getByText("No matching knowledge was found in this workspace.")).toBeVisible();

  const sourceForm = page.getByRole("form", { name: "Add a knowledge source" });
  const addButton = sourceForm.locator('button[type="submit"]');
  await expect(addButton).toBeDisabled();
  await sourceForm.getByLabel("Source title").fill(title);
  await sourceForm.getByLabel("Runbook content").fill(content);
  await sourceForm.getByLabel("Source URI (optional)").fill(`https://runbooks.example.test/${marker}`);
  await sourceForm.getByLabel("Author (optional)").fill("Incident Response");
  await sourceForm.getByLabel("License (optional)").fill("internal");

  const sourceResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await addButton.click();
  await started;
  await expect(addButton).toBeDisabled();
  await expect(sourceForm.getByRole("status")).toContainText("Saving and indexing source");
  await sourceForm.evaluate((form) => form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
  expect(postCount).toBe(1);
  releasePost();
  const sourceResponse = await sourceResponsePromise;
  expect(sourceResponse.status()).toBe(201);
  const source = await sourceResponse.json() as { id: string; content_hash: string; title: string };
  expect(source.title).toBe(title);
  await page.unroute("**/api/v1/knowledge/sources");
  await expect(sourceForm.getByRole("status")).toContainText(source.id);
  await expect(sourceForm.getByRole("status")).toContainText(source.content_hash);

  // Simulate a transport interruption only; successful data still comes from the real API.
  let failOneSearch = true;
  await page.route("**/api/v1/knowledge/search?**", async (route) => {
    if (failOneSearch) {
      failOneSearch = false;
      await route.abort("failed");
      return;
    }
    await route.fallback();
  });
  const searchForm = page.getByRole("form", { name: "Search workspace knowledge" });
  await searchForm.getByLabel("Search runbooks and knowledge").fill(marker);
  await searchForm.getByRole("button", { name: "Search knowledge" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Could not search knowledge" })).toBeVisible();
  const searchResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes("/api/v1/knowledge/search?"),
  );
  await page.getByRole("button", { name: "Retry search" }).click();
  const searchResponse = await searchResponsePromise;
  expect(searchResponse.status()).toBe(200);
  const results = await searchResponse.json() as { chunk_id: string; source_id: string; content: string }[];
  expect(results.some((row) => row.source_id === source.id && row.content.includes(marker))).toBe(true);
  const displayedResults = page.getByRole("list", { name: "Knowledge search results" });
  await expect(displayedResults).toContainText(marker);
  await expect(displayedResults).toContainText("&lt;script&gt;alert('safe')&lt;/script&gt;");
  expect(await page.locator("script").count()).toBe(initialScriptCount);

  const isolatedSearch = await page.request.get(
    `http://api:8000/api/v1/knowledge/search?q=${encodeURIComponent(marker)}&top_k=5`,
    { headers: { Authorization: workspace.secondaryAuthorization } },
  );
  expect(isolatedSearch.status()).toBe(200);
  expect(JSON.stringify(await isolatedSearch.json())).not.toContain(marker);
  await page.unroute("**/api/v1/knowledge/search?**");

  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByRole("heading", { name: "Knowledge and runbooks" })).toBeVisible();
    const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(pageWidth, `page should not overflow horizontally at ${width}px`).toBeLessThanOrEqual(width);
  }
});

test("rejects source field boundaries and malformed HTML safely", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  const sourceForm = page.getByRole("form", { name: "Add a knowledge source" });
  const addButton = sourceForm.getByRole("button", { name: "Add runbook" });
  await expect(addButton).toBeDisabled();

  const title = sourceForm.getByLabel("Source title");
  const content = sourceForm.getByLabel("Runbook content");
  const uri = sourceForm.getByLabel("Source URI (optional)");
  const author = sourceForm.getByLabel("Author (optional)");
  const license = sourceForm.getByLabel("License (optional)");
  await title.fill("x".repeat(241));
  await expect(title).toHaveValue("x".repeat(241));
  await expect(addButton).toBeDisabled();
  await content.fill("valid runbook text");
  await expect(addButton).toBeDisabled();

  await title.fill("x".repeat(240));
  await uri.fill("u".repeat(2048));
  await author.fill("a".repeat(240));
  await license.fill("l".repeat(120));
  await content.fill("x".repeat(500_000));
  await expect(addButton).toBeEnabled();

  await uri.fill("u".repeat(2049));
  await expect(addButton).toBeDisabled();
  await uri.fill("u".repeat(2048));
  await author.fill("a".repeat(241));
  await expect(addButton).toBeDisabled();
  await author.fill("a".repeat(240));
  await license.fill("l".repeat(121));
  await expect(addButton).toBeDisabled();
  await license.fill("l".repeat(120));

  await content.fill("😀".repeat(125_001)); // 125,001 Unicode characters exceed the 500,000-byte API limit.
  await expect(addButton).toBeDisabled();
  await content.fill("<script>alert('not trusted')</script>");
  await expect(addButton).toBeEnabled(); // HTML rejection is authoritative at the real API boundary.
  const rejectedPost = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await addButton.click();
  expect((await rejectedPost).status()).toBe(422);
  await expect(sourceForm.getByRole("alert")).toContainText("valid plain Markdown or text");

  const searchForm = page.getByRole("form", { name: "Search workspace knowledge" });
  const query = searchForm.getByLabel("Search runbooks and knowledge");
  await query.fill("q".repeat(1000));
  await expect(searchForm.getByRole("button", { name: "Search knowledge" })).toBeEnabled();
  await query.fill("q".repeat(1001));
  await expect(query).toHaveValue("q".repeat(1001));
  await expect(searchForm.getByRole("button", { name: "Search knowledge" })).toBeDisabled();
});

test("validates Unicode code points without truncating or submitting over-limit values", async ({ page }) => {
  test.setTimeout(60_000);
  let sourcePosts = 0;
  let searches = 0;
  await page.route("**/api/v1/knowledge/sources", async (route) => {
    if (route.request().method() === "POST") sourcePosts += 1;
    await route.fallback();
  });
  await page.route("**/api/v1/knowledge/search?**", async (route) => {
    searches += 1;
    await route.fallback();
  });
  await page.goto("/");

  const sourceForm = page.getByRole("form", { name: "Add a knowledge source" });
  const title = sourceForm.getByLabel("Source title");
  await title.fill("😀".repeat(240));
  await sourceForm.getByLabel("Runbook content").fill("Unicode boundary runbook content.");
  const sourceResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await sourceForm.getByRole("button", { name: "Add runbook" }).click();
  expect((await sourceResponsePromise).status()).toBe(201);
  await expect(sourceForm.getByRole("status")).toContainText("Source indexed:", { timeout: 20_000 });
  expect(sourcePosts).toBe(1);

  await title.fill("😀".repeat(241));
  await expect(title).toHaveValue("😀".repeat(241));
  const addButton = sourceForm.getByRole("button", { name: "Add runbook" });
  await expect(addButton).toBeDisabled();
  await sourceForm.evaluate((form) => form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
  expect(sourcePosts).toBe(1);

  const searchForm = page.getByRole("form", { name: "Search workspace knowledge" });
  const query = searchForm.getByLabel("Search runbooks and knowledge");
  const searchButton = searchForm.getByRole("button", { name: "Search knowledge" });
  await query.fill("😀".repeat(1000));
  await expect(query).toHaveValue("😀".repeat(1000));
  const searchResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes("/api/v1/knowledge/search?"),
  );
  await searchButton.click();
  expect((await searchResponsePromise).status()).toBe(200);
  expect(searches).toBe(1);

  await query.fill("😀".repeat(1001));
  await expect(query).toHaveValue("😀".repeat(1001));
  await expect(searchButton).toBeDisabled();
  await searchForm.evaluate((form) => form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
  expect(searches).toBe(1);
});

test("reports an embedding provider outage safely and retries successfully", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  const sourceForm = page.getByRole("form", { name: "Add a knowledge source" });
  await sourceForm.getByLabel("Source title").fill("Provider retry runbook");
  await sourceForm.getByLabel("Runbook content").fill("incidentlens-e2e-provider-unavailable-once retry scenario.");

  const failedResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await sourceForm.getByRole("button", { name: "Add runbook" }).click();
  expect((await failedResponsePromise).status()).toBe(502);
  const safeError = sourceForm.getByRole("alert");
  await expect(safeError).toContainText("knowledge provider is unavailable");
  await expect(safeError).not.toContainText("Traceback");
  await expect(safeError).not.toContainText("embedding_upstream");

  const retryResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await safeError.getByRole("button", { name: "Retry save" }).click();
  const retryResponse = await retryResponsePromise;
  expect(retryResponse.status()).toBe(201);
  const source = await retryResponse.json() as { id: string };
  await expect(sourceForm.getByRole("status")).toContainText(source.id);
});

test("a slower earlier search cannot overwrite the newer query result", async ({ page, workspace }) => {
  test.setTimeout(60_000);
  const first = unique("earlier-query");
  const second = unique("latest-query");
  await page.goto("/");
  const sourceForm = page.getByRole("form", { name: "Add a knowledge source" });
  const sourceTitle = sourceForm.getByLabel("Source title");
  const sourceContent = sourceForm.getByLabel("Runbook content");
  const sourceUri = sourceForm.getByLabel("Source URI (optional)");
  const sourceResponse = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await sourceTitle.fill(`Runbook ${first}`);
  await sourceContent.fill(`# ${first}\n\nThe quartzrelay procedure belongs only to marker ${first}.`);
  await sourceUri.fill(`https://runbooks.example.test/${first}`);
  await sourceForm.getByRole("button", { name: "Add runbook" }).click();
  const firstSourceResponse = await sourceResponse;
  expect(firstSourceResponse.status()).toBe(201);
  const firstSource = await firstSourceResponse.json() as { id: string };
  await expect(sourceForm.getByRole("status")).toContainText(firstSource.id, { timeout: 20_000 });

  const secondSourceResponse = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await sourceTitle.fill(`Runbook ${second}`);
  await sourceContent.fill(`# ${second}\n\nThe birchrelay procedure belongs only to marker ${second}.`);
  await sourceUri.fill(`https://runbooks.example.test/${second}`);
  await sourceForm.getByRole("button", { name: "Add runbook" }).click();
  const secondSourceReply = await secondSourceResponse;
  expect(secondSourceReply.status()).toBe(201);
  const secondSource = await secondSourceReply.json() as { id: string };
  await expect(sourceForm.getByRole("status")).toContainText(secondSource.id, { timeout: 20_000 });

  let releaseFirst!: () => void;
  let firstStarted!: () => void;
  const firstGate = new Promise<void>((resolve) => { releaseFirst = resolve; });
  const started = new Promise<void>((resolve) => { firstStarted = resolve; });
  let finishFirstHandler!: () => void;
  const firstHandlerFinished = new Promise<void>((resolve) => { finishFirstHandler = resolve; });
  let firstActualResults: { source_id: string; content: string }[] = [];
  const firstQueryUrl = new RegExp(`/api/v1/knowledge/search\\?q=${encodeURIComponent(first)}`);
  await page.route("**/api/v1/knowledge/search?**", async (route) => {
    if (route.request().url().includes(encodeURIComponent(first))) {
      const actualResponse = await route.fetch({ headers: { ...route.request().headers(), authorization: workspace.ownerAuthorization } });
      firstActualResults = await actualResponse.json() as { source_id: string; content: string }[];
      firstStarted();
      await firstGate;
      try { await route.fulfill({ response: actualResponse }); } catch { /* The UI aborts the obsolete request. */ }
      finally { finishFirstHandler(); }
      return;
    }
    await route.fallback();
  });
  const searchForm = page.getByRole("form", { name: "Search workspace knowledge" });
  const query = searchForm.getByLabel("Search runbooks and knowledge");
  const searchButton = searchForm.getByRole("button", { name: "Search knowledge" });
  await query.fill(first);
  const firstRequestFailed = page.waitForEvent("requestfailed", (request) => firstQueryUrl.test(request.url()));
  await searchButton.click();
  await started;
  await query.fill(second);
  const secondResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes(encodeURIComponent(second)),
  );
  await searchButton.click();
  const secondResponse = await secondResponsePromise;
  expect(secondResponse.status()).toBe(200);
  const secondActualResults = await secondResponse.json() as { source_id: string; content: string }[];
  expect(firstActualResults[0]?.source_id).toBe(firstSource.id);
  expect(secondActualResults[0]?.source_id).toBe(secondSource.id);
  const searchRows = page.locator(".knowledge-result");
  await expect(searchRows.first()).toContainText(`Runbook ${second}`);
  const displayedSecondResults = await searchRows.allTextContents();
  await firstRequestFailed;
  releaseFirst();
  await firstHandlerFinished;
  expect(await searchRows.allTextContents()).toEqual(displayedSecondResults);
  expect((await searchRows.first().textContent()) ?? "").toContain(`Runbook ${second}`);
});
