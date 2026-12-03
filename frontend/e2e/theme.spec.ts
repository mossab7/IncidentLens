import { expect, test } from "@playwright/test";

test("theme preference survives reload, handles invalid storage, keyboard input and responsive layouts", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  const light = page.getByRole("button", { name: "Light", exact: true });
  const dark = page.getByRole("button", { name: "Dark", exact: true });
  await expect(dark).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("dark");
  await page.evaluate(() => localStorage.setItem("incidentlens-theme", "sepia"));
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("dark");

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
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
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

test("selected theme persists through real knowledge, investigation, and chat workflow", async ({ page }) => {
  test.setTimeout(90_000);
  const marker = `theme-flow-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  await page.goto("/");
  await page.getByRole("button", { name: "Light", exact: true }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");

  await page.getByLabel("Source title").fill(`Runbook ${marker}`);
  await page.getByLabel("Runbook content").fill(`# ${marker}\n\nFor ${marker}, inspect the worker queue and database readiness before restarting the worker.`);
  const sourceResponse = page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/knowledge/sources"));
  await page.getByRole("button", { name: "Add runbook" }).click();
  expect((await sourceResponse).status()).toBe(201);
  await expect(page.getByRole("status").filter({ hasText: "Source indexed" })).toContainText(marker);

  await page.getByLabel("New incident").fill(`Incident ${marker}`);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const incident = page.getByRole("listitem").filter({ hasText: `Incident ${marker}` });
  const investigationResponse = page.waitForResponse((response) => response.request().method() === "POST" && /\/api\/v1\/incidents\/[^/]+\/investigations$/.test(response.url()));
  await incident.getByRole("button", { name: "Investigate" }).click();
  expect((await investigationResponse).status()).toBe(202);
  await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 25_000 });

  await page.getByLabel("Ask about this investigation").fill("What evidence supports the finding?");
  const chatAccepted = page.waitForResponse((response) => response.request().method() === "POST" && /\/api\/v1\/investigations\/[^/]+\/chat\/turns$/.test(response.url()));
  await page.getByRole("button", { name: "Send" }).click();
  expect((await chatAccepted).status()).toBe(202);
  const assistant = page.locator("article[data-role='assistant']").last();
  await expect(assistant).toContainText("Finding:", { timeout: 25_000 });
  await expect(assistant.getByRole("link", { name: /Evidence/ }).first()).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("incidentlens-theme"))).toBe("light");

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.getByRole("button", { name: "Light", exact: true })).toHaveAttribute("aria-pressed", "true");
});
