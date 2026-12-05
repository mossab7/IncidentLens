import { basename } from "node:path";
import { expect, test as base } from "@playwright/test";
import type { Page } from "@playwright/test";

export interface WorkspaceCredentials {
  ownerToken: string;
  ownerAuthorization: string;
  ownerSlug: string;
  secondaryToken: string;
  secondaryAuthorization: string;
  secondarySlug: string;
  viewerToken: string;
  viewerAuthorization: string;
  responderToken: string;
  responderAuthorization: string;
}

type Fixtures = { workspace: WorkspaceCredentials };

export function parseWorkspaceIdentities(encoded: string): Map<string, WorkspaceCredentials> {
  if (!encoded) throw new Error("E2E_SPEC_IDENTITIES must not be empty");
  const identities = new Map<string, WorkspaceCredentials>();
  const seenTokens = new Set<string>();
  const seenSlugs = new Set<string>();
  for (const entry of encoded.split(";")) {
    const [spec, ownerToken, ownerSlug, secondaryToken, secondarySlug, viewerToken, responderToken, ...extra] = entry.split("|");
    if (!/^[a-z0-9][a-z0-9-]*$/.test(spec ?? "") || !ownerToken || !ownerSlug || !secondaryToken || !secondarySlug || !viewerToken || !responderToken || extra.length > 0) {
      throw new Error(`Malformed E2E workspace identity entry: ${entry}`);
    }
    if (identities.has(spec)) throw new Error(`Duplicate E2E workspace identity for spec ${spec}`);
    if (new Set([ownerToken, secondaryToken, viewerToken, responderToken]).size !== 4 || ownerSlug === secondarySlug) {
      throw new Error(`Owner, secondary, and role E2E credentials must be distinct for spec ${spec}`);
    }
    if (![ownerToken, secondaryToken, viewerToken, responderToken].every((token) => /^[A-Za-z0-9_-]+$/.test(token))) {
      throw new Error(`Malformed E2E credential token for spec ${spec}`);
    }
    for (const token of [ownerToken, secondaryToken, viewerToken, responderToken]) {
      if (seenTokens.has(token)) throw new Error(`E2E workspace token is reused by spec ${spec}`);
      seenTokens.add(token);
    }
    for (const slug of [ownerSlug, secondarySlug]) {
      if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(slug)) throw new Error(`Invalid E2E workspace slug for spec ${spec}`);
      if (seenSlugs.has(slug)) throw new Error(`E2E workspace slug is reused by spec ${spec}`);
      seenSlugs.add(slug);
    }
    identities.set(spec, {
      ownerToken,
      ownerAuthorization: `Bearer ${ownerToken}`,
      ownerSlug,
      secondaryToken,
      secondaryAuthorization: `Bearer ${secondaryToken}`,
      secondarySlug,
      viewerToken,
      viewerAuthorization: `Bearer ${viewerToken}`,
      responderToken,
      responderAuthorization: `Bearer ${responderToken}`,
    });
  }
  if (identities.size === 0) throw new Error("At least one E2E workspace identity is required");
  return identities;
}

export function requireWorkspaceIdentity(identities: Map<string, WorkspaceCredentials>, spec: string): WorkspaceCredentials {
  const credentials = identities.get(spec);
  if (!credentials) throw new Error(`No isolated workspace credentials configured for spec ${spec}`);
  return credentials;
}

function readWorkspaceIdentities(): Map<string, WorkspaceCredentials> {
  const encoded = process.env.E2E_SPEC_IDENTITIES;
  if (!encoded) return new Map();
  return parseWorkspaceIdentities(encoded);
}

const workspaceIdentities = readWorkspaceIdentities();

export const test = base.extend<Fixtures>({
  workspace: [async ({}, use, testInfo) => {
    const spec = basename(testInfo.file).replace(/\.spec\.ts$/, "");
    await use(requireWorkspaceIdentity(workspaceIdentities, spec));
  }, { auto: true }],
});

export async function authenticate(page: Page, token: string): Promise<void> {
  await page.goto("/");
  await connectCredential(page, token);
}

export async function connectCredential(page: Page, token: string): Promise<void> {
  await page.getByLabel("Bearer credential").fill(token);
  const sessionResponsePromise = page.waitForResponse((response) => response.url().endsWith("/api/v1/session"));
  await page.getByRole("button", { name: "Connect" }).click();
  const sessionResponse = await sessionResponsePromise;
  expect(sessionResponse.status()).toBe(200);
  expect(sessionResponse.request().headers().authorization).toBe(`Bearer ${token}`);
  await expect(page.getByRole("status").filter({ hasText: "Workspace:" })).toBeVisible();
}

export { expect };
export type { Page } from "@playwright/test";
