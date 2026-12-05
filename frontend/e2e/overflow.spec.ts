import { authenticate, expect, test } from "./fixtures";

function unique(label: string): string {
  return `${label}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

async function assertNoHorizontalOverflow(page: import("@playwright/test").Page, width: number): Promise<void> {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
  });
  const layout = await page.evaluate(() => {
    const root = document.documentElement;
    const overflowing = Array.from(document.body.querySelectorAll<HTMLElement>("*"))
      .map((element) => {
        const rect = element.getBoundingClientRect();
        return {
          selector: element.id ? `#${CSS.escape(element.id)}` : `${element.tagName.toLowerCase()}${element.className && typeof element.className === "string" ? `.${element.className.trim().split(/\s+/).join(".")}` : ""}`,
          text: (element.innerText ?? "").slice(0, 120),
          left: Math.round(rect.left),
          right: Math.round(rect.right),
          width: Math.round(rect.width),
          clientWidth: element.clientWidth,
          scrollWidth: element.scrollWidth,
          whiteSpace: getComputedStyle(element).whiteSpace,
          overflowWrap: getComputedStyle(element).overflowWrap,
          wordBreak: getComputedStyle(element).wordBreak,
        };
      })
      .filter((element) => element.right > root.clientWidth + 1 || element.left < -1 || element.scrollWidth > element.clientWidth + 1)
      .sort((left, right) => right.right - right.left - (left.right - left.left))
    const offPage = overflowing.filter((element) => element.right > root.clientWidth + 1 || element.left < -1);
    return {
      documentWidth: root.scrollWidth,
      viewportWidth: root.clientWidth,
      overflowingCount: overflowing.length,
      overflowing: overflowing.slice(0, 12),
      offPageCount: offPage.length,
      offPage: offPage.slice(0, 12),
    };
  });
  expect(layout.documentWidth, `horizontal overflow at ${width}px: ${JSON.stringify(layout)}`).toBeLessThanOrEqual(width);
  expect(layout.offPageCount, `elements extending beyond ${width}px viewport: ${JSON.stringify(layout)}`).toBe(0);
}

test("long persisted knowledge and investigation evidence remain inspectable without horizontal page overflow", async ({ page, workspace }) => {
  test.setTimeout(120_000);
  const marker = unique("overflow-evidence");
  const uri = `https://runbooks.example.test/${"unbroken-segment".repeat(90)}`;
  const longJson = JSON.stringify({
    marker,
    unicode: "service-Δelta-東京-🛰️",
    payload: `${marker} ${"queue_depth=17, retry_after=30s, verify database readiness before restarting. ".repeat(90)}`,
  });
  expect(uri.length).toBeLessThanOrEqual(2048);
  expect(longJson.length).toBeGreaterThan(3_072);

  await page.setViewportSize({ width: 1280, height: 900 });
  await authenticate(page, workspace.ownerToken);
  await page.setViewportSize({ width: 320, height: 900 });
  const emptyQuery = unique("empty-knowledge");
  await page.getByLabel("Search runbooks and knowledge").fill(emptyQuery);
  const emptySearch = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes("/api/v1/knowledge/search?"),
  );
  await page.getByRole("button", { name: "Search knowledge" }).click();
  const emptySearchResponse = await emptySearch;
  expect(emptySearchResponse.status()).toBe(200);
  expect(await emptySearchResponse.json()).toEqual([]);
  await expect(page.getByText("No matching knowledge was found in this workspace.")).toBeVisible();
  await assertNoHorizontalOverflow(page, 320);
  await page.setViewportSize({ width: 1280, height: 900 });

  await page.getByLabel("Source title").fill(`Runbook ${marker}`);
  await page.getByLabel("Runbook content").fill(longJson);
  await page.getByLabel("Source URI (optional)").fill(uri);
  const createSource = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"),
  );
  await page.getByRole("button", { name: "Add runbook" }).click();
  const sourceResponse = await createSource;
  expect(sourceResponse.status()).toBe(201);
  const source = await sourceResponse.json() as { id: string };
  await expect(page.getByRole("status").filter({ hasText: "Source indexed" })).toContainText(source.id, { timeout: 30_000 });

  const query = page.getByLabel("Search runbooks and knowledge");
  await query.fill(marker);
  const search = page.waitForResponse(
    (response) => response.request().method() === "GET" && response.url().includes("/api/v1/knowledge/search?"),
  );
  await page.getByRole("button", { name: "Search knowledge" }).click();
  expect((await search).status()).toBe(200);
  const result = page.locator(".knowledge-result").filter({ hasText: marker }).first();
  await expect(result).toBeVisible();
  await expect(result).toContainText(uri);

  await page.getByLabel("New incident").fill(`Incident ${marker}`);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: `Incident ${marker}` });
  const investigationAccepted = page.waitForResponse(
    (response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()),
  );
  await incident.getByRole("button", { name: "Investigate" }).click();
  expect((await investigationAccepted).status()).toBe(202);
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 30_000 });

  const findingEvidence = page.locator(".evidence-card").filter({ hasText: "search_knowledge" });
  await expect(findingEvidence).toBeVisible();
  const findingEvidenceId = await findingEvidence.locator("dl div").filter({ hasText: "Evidence ID" }).locator("dd").innerText();
  const findingCitation = page.locator(".evidence-links button").filter({ hasText: `Evidence ${findingEvidenceId.slice(0, 8)}` }).first();
  await expect(findingCitation).toBeVisible();
  await findingCitation.click();
  await expect(findingEvidence).toBeInViewport();
  await findingEvidence.getByText("View evidence data").click();
  const findingJson = findingEvidence.locator("pre");
  await expect(findingJson).toContainText(marker);
  await expect(findingJson).toContainText("service-Δelta-東京-🛰️");

  const chatInput = page.getByLabel("Ask about this investigation");
  await chatInput.fill("What evidence supports this investigation?");
  const turnAccepted = page.waitForResponse(
    (response) => response.request().method() === "POST" && /\/api\/v1\/investigations\/[^/]+\/chat\/turns$/.test(response.url()),
  );
  await page.getByRole("button", { name: "Send" }).click();
  expect((await turnAccepted).status()).toBe(202);
  const assistant = page.locator("article[data-role='assistant']").last();
  await expect(assistant).toContainText("Finding:", { timeout: 30_000 });
  const citation = assistant.getByRole("link", { name: /Evidence/ }).first();
  await expect(citation).toBeVisible();
  const href = await citation.getAttribute("href");
  expect(href).toMatch(/^#evidence-/);
  const chatEvidence = page.locator(href!);
  await expect(chatEvidence).toContainText("search_knowledge");
  const chatJson = chatEvidence.locator("pre");
  await expect(chatJson).toContainText(marker);
  await expect(chatJson).toContainText(uri);
  await expect(chatJson).toContainText("service-Δelta-東京-🛰️");

  for (const theme of ["dark", "light"] as const) {
    const themeControl = page.getByRole("button", { name: theme === "dark" ? "Dark" : "Light", exact: true });
    await themeControl.click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expect(themeControl).toHaveAttribute("aria-pressed", "true");
    await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe(theme);

    for (const width of [320, 768, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await assertNoHorizontalOverflow(page, width);
      await expect(findingJson).toContainText(marker);
      await expect(findingJson).toContainText(uri);
      await expect(chatJson).toContainText(marker);
      await expect(chatJson).toContainText(uri);
      await expect(findingCitation).toBeVisible();
      await expect(citation).toBeVisible();
    }
  }

});
