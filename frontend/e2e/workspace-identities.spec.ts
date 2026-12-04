import { expect, parseWorkspaceIdentities, requireWorkspaceIdentity, test } from "./fixtures";

test("validates per-spec owner and secondary workspace identities", async ({ page, workspace }) => {
  expect(workspace.ownerToken).not.toBe(workspace.secondaryToken);
  expect(workspace.ownerSlug).not.toBe(workspace.secondarySlug);

  expect(() => parseWorkspaceIdentities("")).toThrow("must not be empty");
  expect(() => parseWorkspaceIdentities("chat|token-only")).toThrow("Malformed E2E workspace identity");
  expect(() => parseWorkspaceIdentities("chat|same|owner|same|secondary")).toThrow("must be distinct");
  expect(() => parseWorkspaceIdentities("chat|owner|same|secondary|same")).toThrow("must be distinct");
  expect(() => parseWorkspaceIdentities(
    "chat|owner|chat-owner|secondary|chat-secondary;chat|other|other-owner|other-secondary|other-secondary-workspace",
  )).toThrow("Duplicate E2E workspace identity");
  expect(() => parseWorkspaceIdentities(
    "chat|owner|chat-owner|secondary|chat-secondary;incidents|owner|incident-owner|incident-secondary|incident-secondary-workspace",
  )).toThrow("token is reused");

  const identities = parseWorkspaceIdentities(
    "chat|chat-owner|chat-owner-ws|chat-secondary|chat-secondary-ws;incidents|incident-owner|incident-owner-ws|incident-secondary|incident-secondary-ws",
  );
  expect(requireWorkspaceIdentity(identities, "chat").ownerAuthorization).toBe("Bearer chat-owner");
  expect(() => requireWorkspaceIdentity(identities, "missing-spec")).toThrow("No isolated workspace credentials");

  const autoProvisionRequests = await Promise.all([
    page.request.get("http://api:8000/api/v1/incidents", { headers: { Authorization: workspace.ownerAuthorization } }),
    page.request.get("http://api:8000/api/v1/incidents", { headers: { Authorization: workspace.ownerAuthorization } }),
  ]);
  expect(autoProvisionRequests.map((response) => response.status())).toEqual([200, 200]);

  const marker = `workspace-isolation-${Date.now()}`;
  const createdIncident = await page.request.post("http://api:8000/api/v1/incidents", {
    headers: { Authorization: workspace.ownerAuthorization },
    data: { title: marker, severity: "warning", labels: {} },
  });
  expect(createdIncident.status()).toBe(201);
  const { id } = await createdIncident.json() as { id: string };

  await page.goto("/");
  const frontendOrigin = new URL(process.env.E2E_BASE_URL ?? "http://localhost:5173").origin;
  expect(new URL(page.url()).origin).toBe(frontendOrigin);
  await expect(page.getByRole("listitem").filter({ hasText: marker })).toBeVisible();

  const secondaryRequest = page.waitForRequest(
    (request) => request.method() === "GET" && request.url().endsWith(`/api/v1/incidents/${id}`),
  );
  const secondaryResponse = await page.evaluate(async ({ incidentId, authorization }) => {
    const response = await fetch(`http://api:8000/api/v1/incidents/${incidentId}`, {
      headers: { Authorization: authorization },
    });
    return response.status;
  }, { incidentId: id, authorization: workspace.secondaryAuthorization });
  expect(secondaryResponse).toBe(404);
  const realSecondaryRequest = await secondaryRequest;
  expect(realSecondaryRequest.headers().authorization).toBe(workspace.secondaryAuthorization);
  expect(realSecondaryRequest.headers().origin).toBe(frontendOrigin);

  const repeatedMarker = `same-marker-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const ownerRecordResponse = await page.request.post("http://api:8000/api/v1/incidents", {
    headers: { Authorization: workspace.ownerAuthorization },
    data: { title: repeatedMarker, severity: "warning", labels: { marker_scope: "owner" } },
  });
  const secondaryRecordResponse = await page.request.post("http://api:8000/api/v1/incidents", {
    headers: { Authorization: workspace.secondaryAuthorization },
    data: { title: repeatedMarker, severity: "warning", labels: { marker_scope: "secondary" } },
  });
  expect(ownerRecordResponse.status()).toBe(201);
  expect(secondaryRecordResponse.status()).toBe(201);
  const ownerRecord = await ownerRecordResponse.json() as { id: string };
  const secondaryRecord = await secondaryRecordResponse.json() as { id: string };
  expect(ownerRecord.id).not.toBe(secondaryRecord.id);

  const [ownerListResponse, secondaryListResponse] = await Promise.all([
    page.request.get("http://api:8000/api/v1/incidents", {
      headers: { Authorization: workspace.ownerAuthorization },
    }),
    page.request.get("http://api:8000/api/v1/incidents", {
      headers: { Authorization: workspace.secondaryAuthorization },
    }),
  ]);
  const ownerRecords = await ownerListResponse.json() as Array<{ id: string; title: string }>;
  const secondaryRecords = await secondaryListResponse.json() as Array<{ id: string; title: string }>;
  expect(ownerRecords.some((item) => item.id === ownerRecord.id && item.title === repeatedMarker)).toBe(true);
  expect(ownerRecords.some((item) => item.id === secondaryRecord.id)).toBe(false);
  expect(secondaryRecords.some((item) => item.id === secondaryRecord.id && item.title === repeatedMarker)).toBe(true);
  expect(secondaryRecords.some((item) => item.id === ownerRecord.id)).toBe(false);

  const secondaryWorkspace = await page.request.get("http://api:8000/api/v1/incidents", {
    headers: { Authorization: workspace.secondaryAuthorization },
  });
  expect(secondaryWorkspace.status()).toBe(200);
  const missingToken = await page.request.get("http://api:8000/api/v1/incidents");
  const unknownToken = await page.request.get("http://api:8000/api/v1/incidents", {
    headers: { Authorization: "Bearer e2e-unknown-token" },
  });
  expect(missingToken.status()).toBe(401);
  expect(unknownToken.status()).toBe(401);
});
