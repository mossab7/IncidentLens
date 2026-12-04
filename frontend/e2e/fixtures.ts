import { basename } from "node:path";
import { expect, test as base } from "@playwright/test";

export interface WorkspaceCredentials {
  ownerToken: string;
  ownerAuthorization: string;
  ownerSlug: string;
  secondaryToken: string;
  secondaryAuthorization: string;
  secondarySlug: string;
}

type Fixtures = { workspace: WorkspaceCredentials };

export function parseWorkspaceIdentities(encoded: string): Map<string, WorkspaceCredentials> {
  if (!encoded) throw new Error("E2E_SPEC_IDENTITIES must not be empty");
  const identities = new Map<string, WorkspaceCredentials>();
  const seenTokens = new Set<string>();
  const seenSlugs = new Set<string>();
  for (const entry of encoded.split(";")) {
    const [spec, ownerToken, ownerSlug, secondaryToken, secondarySlug, ...extra] = entry.split("|");
    if (!/^[a-z0-9][a-z0-9-]*$/.test(spec ?? "") || !ownerToken || !ownerSlug || !secondaryToken || !secondarySlug || extra.length > 0) {
      throw new Error(`Malformed E2E workspace identity entry: ${entry}`);
    }
    if (identities.has(spec)) throw new Error(`Duplicate E2E workspace identity for spec ${spec}`);
    if (ownerToken === secondaryToken || ownerSlug === secondarySlug) {
      throw new Error(`Owner and secondary E2E credentials must be distinct for spec ${spec}`);
    }
    for (const token of [ownerToken, secondaryToken]) {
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
  if (!encoded) {
    return new Map([["default", {
      ownerToken: "dev-owner-token",
      ownerAuthorization: "Bearer dev-owner-token",
      ownerSlug: "demo",
      secondaryToken: "dev-secondary-token",
      secondaryAuthorization: "Bearer dev-secondary-token",
      secondarySlug: "secondary",
    }]]);
  }
  return parseWorkspaceIdentities(encoded);
}

const workspaceIdentities = readWorkspaceIdentities();

export const test = base.extend<Fixtures>({
  workspace: [async ({ page }, use, testInfo) => {
    const spec = basename(testInfo.file).replace(/\.spec\.ts$/, "");
    const credentials = workspaceIdentities.get("default") ?? requireWorkspaceIdentity(workspaceIdentities, spec);
    await page.route("**/api/**", async (route) => {
      const headers = { ...route.request().headers() };
      if (headers.authorization === "Bearer dev-owner-token") {
        headers.authorization = credentials.ownerAuthorization;
      }
      await route.continue({ headers });
    });
    await use(credentials);
  }, { auto: true }],
});

export { expect };
export type { Page } from "@playwright/test";
