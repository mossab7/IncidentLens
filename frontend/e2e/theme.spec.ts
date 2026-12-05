import { authenticate, expect, test } from "./fixtures";

async function expectSettledPageWidth(page: import("@playwright/test").Page, width: number, theme: "light" | "dark") {
  await page.setViewportSize({ width, height: 900 });
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  const layout = await page.evaluate(async () => {
    await Promise.race([
      document.fonts.ready,
      new Promise<void>((resolve) => setTimeout(resolve, 1_000)),
    ]);
    const widths: number[] = [];
    for (let frame = 0; frame < 12; frame += 1) {
      await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
      widths.push(document.documentElement.scrollWidth);
      if (widths.length >= 3 && widths.at(-1) === widths.at(-2) && widths.at(-2) === widths.at(-3)) break;
    }
    const viewport = document.documentElement.clientWidth;
    const offenders = Array.from(document.querySelectorAll("body *"))
      .map((element) => {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        const html = element as HTMLElement;
        const className = typeof html.className === "string" ? html.className : "";
        return {
          selector: `${element.tagName.toLowerCase()}${html.id ? `#${html.id}` : ""}${className ? `.${className.trim().replace(/\s+/g, ".")}` : ""}`,
          text: element.textContent?.trim().replace(/\s+/g, " ").slice(0, 100),
          left: Math.round(rect.left),
          right: Math.round(rect.right),
          width: Math.round(rect.width),
          scrollWidth: html.scrollWidth,
          clientWidth: html.clientWidth,
          overflowX: style.overflowX,
          whiteSpace: style.whiteSpace,
          overflowWrap: style.overflowWrap,
          wordBreak: style.wordBreak,
        };
      })
      .filter((element) => element.right > viewport + 1 || element.left < -1 || element.scrollWidth > element.clientWidth + 1)
      .sort((left, right) =>
        Math.max(right.right - viewport, -right.left, right.scrollWidth - right.clientWidth) -
        Math.max(left.right - viewport, -left.left, left.scrollWidth - left.clientWidth),
      )
      .slice(0, 15);
    return {
      viewport,
      scrollWidth: document.documentElement.scrollWidth,
      documentOverflowX: getComputedStyle(document.documentElement).overflowX,
      bodyOverflowX: getComputedStyle(document.body).overflowX,
      widths,
      offenders,
    };
  });
  expect(
    layout.scrollWidth,
    `${theme} theme at ${width}px should not overflow; layout=${JSON.stringify(layout)}`,
  ).toBeLessThanOrEqual(layout.viewport);
  expect(["hidden", "clip"], `${theme} document must not clip overflow`).not.toContain(layout.documentOverflowX);
  expect(["hidden", "clip"], `${theme} body must not clip overflow`).not.toContain(layout.bodyOverflowX);
}

test("theme preference survives reload, handles invalid storage, keyboard input and responsive layouts", async ({ page, workspace }) => {
  test.setTimeout(60_000);
  await authenticate(page, workspace.ownerToken);
  const light = page.getByRole("button", { name: "Light", exact: true });
  const dark = page.getByRole("button", { name: "Dark", exact: true });
  await expect(dark).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("dark");
  await page.evaluate(() => localStorage.setItem("incidentlens-theme", "sepia"));
  await page.reload();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("dark");
  await authenticate(page, workspace.ownerToken);

  await page.keyboard.press("Tab");
  await expect(light).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dark).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Incidents" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(dark).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(light).toBeFocused();
  await expect.poll(() => light.evaluate((el) => getComputedStyle(el).outlineWidth)).toBe("3px");
  await page.keyboard.press("Enter");
  await expect(light).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.keyboard.press("Tab");
  await expect(dark).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Incidents" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Knowledge and runbooks" })).toBeFocused();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");

  await page.reload();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await authenticate(page, workspace.ownerToken);
  await expect(light).toHaveAttribute("aria-pressed", "true");
  await dark.focus();
  await page.keyboard.press("Space");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("dark");

  // Rapid changes must leave React state, the document theme, and storage in agreement.
  await light.click();
  await dark.click();
  await light.click();
  await expect.poll(() => page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem("incidentlens-theme")])).toEqual(["light", "light"]);

  // Verify the actual error and inconclusive semantic colors remain distinguishable from their surfaces.
  const contrast = async (theme: "light" | "dark") => page.evaluate((selectedTheme) => {
    document.documentElement.dataset.theme = selectedTheme;
    const ratio = (foreground: string, background: string) => {
      const luminance = (color: string) => {
        const values = color.match(/[\d.]+/g)?.slice(0, 3).map(Number) ?? [];
        const linear = values.map((value) => { const channel = value / 255; return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4; });
        return 0.2126 * (linear[0] ?? 0) + 0.7152 * (linear[1] ?? 0) + 0.0722 * (linear[2] ?? 0);
      };
      const a = luminance(foreground);
      const b = luminance(background);
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    };
    const probe = document.createElement("div");
    probe.className = "error";
    document.body.append(probe);
    const panel = document.querySelector("main > section");
    if (!panel) throw new Error("Rendered incident panel is missing");
    panel.append(probe);
    const panelBackground = getComputedStyle(panel).backgroundColor;
    const errorOnPanel = getComputedStyle(probe).color;
    probe.remove();
    const badge = document.createElement("span");
    badge.className = "finding-status finding-inconclusive";
    document.body.append(badge);
    const inconclusive = [getComputedStyle(badge).color, getComputedStyle(badge).backgroundColor];
    badge.remove();
    return { error: ratio(errorOnPanel, panelBackground), inconclusive: ratio(inconclusive[0] ?? "", inconclusive[1] ?? "") };
  }, theme);
  for (const theme of ["dark", "light"] as const) {
    const colors = await contrast(theme);
    expect(colors.error, `${theme} error text contrast`).toBeGreaterThanOrEqual(4.5);
    expect(colors.inconclusive, `${theme} inconclusive badge contrast`).toBeGreaterThanOrEqual(4.5);
  }

  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByRole("heading", { name: "Incident operations" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("selected theme persists through real knowledge, investigation, and chat workflow", async ({ page, workspace }) => {
  test.setTimeout(180_000);
  const marker = `theme-flow-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const longUri = `https://runbooks.example.test/${"sourcepath".repeat(180)}`;
  const longPayload = `${marker} ${"evidencepayload".repeat(240)}`;
  await authenticate(page, workspace.ownerToken);
  await page.getByRole("button", { name: "Light", exact: true }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");

  await page.getByLabel("Source title").fill(`Runbook ${marker}`);
  await page.getByLabel("Runbook content").fill(`# ${marker}\n\nFor ${marker}, inspect the worker queue and database readiness before restarting the worker.\n\n${longPayload}`);
  await page.getByLabel("Source URI (optional)").fill(longUri);
  const sourceResponse = page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"));
  await page.getByRole("button", { name: "Add runbook" }).click();
  const savedSourceResponse = await sourceResponse;
  expect(savedSourceResponse.status()).toBe(201);
  await expect(page.getByRole("status").filter({ hasText: "Source indexed" })).toContainText(marker);

  const knowledgeQuery = page.getByLabel("Search runbooks and knowledge");
  await knowledgeQuery.fill(marker);
  const searchResponsePromise = page.waitForResponse((response) => response.request().method() === "GET" && response.url().includes("/api/v1/knowledge/search?"));
  await page.getByRole("button", { name: "Search knowledge" }).click();
  expect((await searchResponsePromise).status()).toBe(200);
  const knowledgeResults = page.getByRole("list", { name: "Knowledge search results" });
  await expect(knowledgeResults).toContainText(marker);
  await expect(knowledgeResults).toContainText(longUri);
  await expect(knowledgeResults).toContainText(longPayload.slice(0, 96));

  await page.getByLabel("New incident").fill(`Incident ${marker}`);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: `Incident ${marker}` });
  const investigationResponse = page.waitForResponse((response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()));
  await incident.getByRole("button", { name: "Investigate" }).click();
  const acceptedInvestigation = await investigationResponse;
  expect(acceptedInvestigation.status()).toBe(202);
  const investigationId = (await acceptedInvestigation.json() as { id: string }).id;
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 25_000 });

  const detailResponse = await page.request.get(`http://api:8000/api/v1/investigations/${investigationId}`, {
    headers: { Authorization: workspace.ownerAuthorization },
  });
  expect(detailResponse.status()).toBe(200);
  const persisted = await detailResponse.json() as {
    finding: { evidence: { id: string; tool: string; content: Record<string, unknown> }[] };
  };
  const longEvidence = persisted.finding.evidence.find((item) => item.tool === "search_knowledge" && JSON.stringify(item.content).includes(longPayload.slice(0, 96)));
  expect(longEvidence, "the real investigation should persist the long retrieved runbook chunk as evidence").toBeDefined();
  const persistedEvidenceJson = JSON.stringify(longEvidence!.content, null, 2);
  expect(persistedEvidenceJson.length, "the persisted knowledge evidence should be large enough to exercise wrapping").toBeGreaterThan(3_000);
  const findingEvidence = page.locator(`[id="finding-evidence-${longEvidence!.id}"]`);
  await expect(findingEvidence).toBeVisible();
  const findingDetails = findingEvidence.locator("details");
  if (!(await findingDetails.evaluate((element) => (element as HTMLDetailsElement).open))) {
    await findingEvidence.getByText("View evidence data", { exact: true }).click();
  }
  const findingPayload = findingDetails.locator("pre");
  await expect(findingPayload).toBeVisible();
  await expect(findingPayload).toHaveText(persistedEvidenceJson);
  await expect(findingPayload).toContainText(longPayload.slice(0, 96));

  await page.getByLabel("Ask about this investigation").fill("What evidence supports the finding?");
  const chatAccepted = page.waitForResponse((response) => response.request().method() === "POST" && /\/api\/v1\/investigations\/[^/]+\/chat\/turns$/.test(response.url()));
  await page.getByRole("button", { name: "Send" }).click();
  expect((await chatAccepted).status()).toBe(202);
  const assistant = page.locator("article[data-role='assistant']").last();
  await expect(assistant).toContainText("Finding:", { timeout: 25_000 });
  const chatCitation = assistant.getByRole("link", { name: `Evidence ${longEvidence!.id.slice(0, 8)}` });
  await expect(chatCitation).toBeVisible();
  await expect(chatCitation).toHaveAttribute("href", `#evidence-${longEvidence!.id}`);
  await chatCitation.click();
  const chatEvidence = page.locator(`[id="evidence-${longEvidence!.id}"]`);
  await expect(chatEvidence).toBeInViewport();
  const chatPayload = chatEvidence.locator("pre");
  await expect(chatPayload).toBeVisible();
  await expect(chatPayload).toHaveText(persistedEvidenceJson);
  await expect(chatPayload).toContainText(longPayload.slice(0, 96));
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");

  for (const theme of ["light", "dark"] as const) {
    const themeButton = page.getByRole("button", { name: theme === "light" ? "Light" : "Dark", exact: true });
    if ((await themeButton.getAttribute("aria-pressed")) !== "true") await themeButton.click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    for (const width of [320, 768, 1280]) {
      await expectSettledPageWidth(page, width, theme);
      await expect(knowledgeResults).toContainText(longUri);
      const uriDisplay = knowledgeResults.locator("dd").filter({ hasText: longUri }).first();
      await expect(uriDisplay).toContainText(longUri);
      const uriDimensions = await uriDisplay.evaluate((element) => ({
        right: element.getBoundingClientRect().right,
        scrollWidth: element.scrollWidth,
        clientWidth: element.clientWidth,
        overflowWrap: getComputedStyle(element).overflowWrap,
      }));
      expect(uriDimensions.right).toBeLessThanOrEqual(width + 1);
      expect(uriDimensions.scrollWidth).toBeLessThanOrEqual(uriDimensions.clientWidth + 1);
      expect(uriDimensions.overflowWrap).toBe("anywhere");
      const knowledgePayload = knowledgeResults.locator(".knowledge-content").first();
      await expect(knowledgePayload).toBeVisible();
      await expect(knowledgePayload).toContainText(longPayload.slice(0, 96));
      await expect(findingPayload).toBeVisible();
      await expect(findingPayload).toHaveText(persistedEvidenceJson);
      await expect(findingPayload).toContainText(longPayload.slice(0, 96));
      await expect(chatPayload).toBeVisible();
      await expect(chatPayload).toHaveText(persistedEvidenceJson);
      await expect(chatPayload).toContainText(longPayload.slice(0, 96));
      for (const payload of [findingPayload, chatPayload]) {
        const dimensions = await payload.evaluate((element) => {
          const style = getComputedStyle(element);
          return {
            textLength: element.textContent?.length ?? 0,
            scrollWidth: element.scrollWidth,
            clientWidth: element.clientWidth,
            scrollHeight: element.scrollHeight,
            clientHeight: element.clientHeight,
            overflowX: style.overflowX,
            overflowY: style.overflowY,
            whiteSpace: style.whiteSpace,
            overflowWrap: style.overflowWrap,
          };
        });
        expect(dimensions.textLength).toBeGreaterThan(3_000);
        expect(dimensions.scrollWidth <= dimensions.clientWidth || ["auto", "scroll"].includes(dimensions.overflowX)).toBe(true);
        expect(dimensions.scrollHeight <= dimensions.clientHeight || ["auto", "scroll"].includes(dimensions.overflowY)).toBe(true);
      }
    }
  }

  await page.reload();
  await expect(page.getByLabel("Bearer credential")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await authenticate(page, workspace.ownerToken);
  await expect(page.getByRole("button", { name: "Dark", exact: true })).toHaveAttribute("aria-pressed", "true");
});
