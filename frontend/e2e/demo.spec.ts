import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

type Scenario = {
  id: string;
  title: string;
  service: string;
  severity: "info" | "warning" | "critical";
  inputs: {
    counter_initial_increment: number;
    counter_increment_per_second: number;
    log_line: string;
  };
  expected_metrics: {
    name: string;
    labels: Record<string, string>;
    rate_greater_than: number;
  };
  expected_logs: { labels: Record<string, string>; contains: string };
  expected_alert: {
    status: "firing";
    fingerprint_template: string;
    labels: Record<string, string>;
    first_delivery: { deduplicated: boolean; resolved: boolean };
    duplicate_delivery: { deduplicated: boolean; resolved: boolean; same_incident: boolean };
  };
  expected_incident: {
    status: string;
    title: string;
    severity: "info" | "warning" | "critical";
    labels: Record<string, string>;
  };
  expected_investigation: {
    terminal_status: string;
    finding_status: string;
    tool_calls: number;
    evidence_tools: string[];
    metrics_available: boolean;
    minimum_metric_series: number;
    logs_available: boolean;
    log_contains: string;
    root_cause_confirmed: boolean;
    limit: string;
  };
  seed: {
    scenario_id: string;
    version: number;
    emits_log: string;
    expected_event: {
      type: string;
      status_code: number;
      incident_created: boolean;
      deduplicated: boolean;
    };
  };
  reset: {
    workspace_slug: string;
    confirmation: string;
    data_cleared: string[];
    idempotent: boolean;
    preserves: string;
    authorization: string;
  };
};

const manifestPath = process.env.DEMO_SCENARIOS_PATH ?? "/app/demo/scenarios.json";
const manifest = JSON.parse(readFileSync(manifestPath, "utf8")) as {
  schema_version: number;
  decision_mode: string;
  scenarios: Scenario[];
};
const apiUrl = process.env.TEST_API_URL ?? "http://api:8000";
const workloadUrl = process.env.DEMO_WORKLOAD_URL ?? "http://demo-workload:9100";
const prometheusUrl = process.env.DEMO_PROMETHEUS_URL ?? "http://prometheus:9090";
const userToken = process.env.DEMO_WORKSPACE_TOKEN ?? "dev-owner-token";
const webhookToken = process.env.DEMO_ALERTMANAGER_TOKEN ?? "change-me-in-production";
const internalToken = process.env.DEMO_INTERNAL_TOKEN ?? "";
const runId = process.env.DEMO_RUN_ID ?? "";

async function connectToDemo(page: Page) {
  await page.goto("/");
  await page.getByLabel("Bearer credential").fill(userToken);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.locator(".workspace-identity")).toContainText("Workspace: demo");
}

test("@demo runs seven instrumented scenarios through real API, UI, investigation, and SSE", async ({ page, request }) => {
  test.setTimeout(8 * 60_000);
  expect(manifest.schema_version).toBe(1);
  expect(manifest.decision_mode).toBe("deterministic");
  expect(manifest.scenarios).toHaveLength(7);
  expect(new Set(manifest.scenarios.map((scenario) => scenario.id)).size).toBe(7);
  for (const scenario of manifest.scenarios) {
    expect(scenario.seed.scenario_id).toBe(scenario.id);
    expect(scenario.seed.emits_log).toBe(scenario.inputs.log_line);
    expect(scenario.seed.expected_event.incident_created).toBe(true);
    expect(scenario.reset.idempotent).toBe(true);
  }
  expect(internalToken.length).toBeGreaterThanOrEqual(32);
  expect(runId).toMatch(/^[0-9a-f]{32}$/);

  const auth = { Authorization: `Bearer ${userToken}` };
  const internal = { "X-Demo-Token": internalToken };
  const unauthorizedReset = await request.post(`${apiUrl}/api/v1/demo/reset`, {
    data: { confirm: manifest.scenarios[0].reset.confirmation },
  });
  expect(unauthorizedReset.status()).toBe(401);
  const crossWorkspaceReset = await request.post(`${apiUrl}/api/v1/demo/reset`, {
    headers: { Authorization: "Bearer dev-secondary-token" },
    data: { confirm: manifest.scenarios[0].reset.confirmation },
  });
  expect(crossWorkspaceReset.status()).toBe(404);
  const underprivilegedReset = await request.post(`${apiUrl}/api/v1/demo/reset`, {
    headers: { Authorization: "Bearer dev-responder-token" },
    data: { confirm: manifest.scenarios[0].reset.confirmation },
  });
  expect(underprivilegedReset.status()).toBe(403);
  const badConfirmation = await request.post(`${apiUrl}/api/v1/demo/reset`, {
    headers: auth,
    data: { confirm: "reset everything" },
  });
  expect(badConfirmation.status()).toBe(422);
  const badWorkloadToken = await request.post(`${workloadUrl}/reset`, { data: {} });
  expect(badWorkloadToken.status()).toBe(401);
  const malformedActivation = await request.post(`${workloadUrl}/activate`, {
    headers: { ...internal, "Content-Type": "application/json" },
    data: Buffer.from("{"),
  });
  expect(malformedActivation.status()).toBe(400);
  expect(await malformedActivation.json()).toMatchObject({
    detail: "scenario request must be valid JSON",
  });
  const unknownScenario = await request.post(`${workloadUrl}/activate`, {
    headers: internal,
    data: { scenario_id: "not-in-manifest" },
  });
  expect(unknownScenario.status()).toBe(404);
  const workloadReset = await request.post(`${workloadUrl}/reset`, {
    headers: internal,
    data: {},
  });
  expect(workloadReset.status()).toBe(200);
  const workspaceReset = await request.post(`${apiUrl}/api/v1/demo/reset`, {
    headers: auth,
    data: { confirm: manifest.scenarios[0].reset.confirmation },
  });
  expect(workspaceReset.status()).toBe(200);

  for (const scenario of manifest.scenarios) {
    const activation = await request.post(`${workloadUrl}/activate`, {
      headers: internal,
      data: { scenario_id: scenario.id },
    });
    expect(activation.status()).toBe(202);

    const expectedMetrics = scenario.expected_metrics;
    const selectors = Object.entries(expectedMetrics.labels)
      .map(([key, value]) => `${key}="${value}"`)
      .join(",");
    const query = `sum(rate(${expectedMetrics.name}{${selectors}}[1m]))`;
    await expect.poll(async () => {
      const response = await request.get(`${prometheusUrl}/api/v1/query`, { params: { query } });
      if (response.status() !== 200) return false;
      const body = await response.json() as { data?: { result?: unknown[] } };
      const sample = body.data?.result?.[0] as { value?: [number, string] } | undefined;
      return Boolean(sample?.value && Number(sample.value[1]) > expectedMetrics.rate_greater_than);
    }, { timeout: 30_000, intervals: [250, 500, 1000] }).toBe(true);

    const alert = {
      status: scenario.expected_alert.status,
      fingerprint: scenario.expected_alert.fingerprint_template
        .replace("{run_id}", runId)
        .replace("{scenario_id}", scenario.id),
      startsAt: "2026-01-01T00:00:00Z",
      labels: scenario.expected_alert.labels,
      annotations: { summary: scenario.title },
    };
    const firstDelivery = await request.post(`${apiUrl}/api/v1/webhooks/alertmanager`, {
      headers: { "X-Alertmanager-Token": webhookToken },
      data: { alerts: [alert] },
    });
    expect(firstDelivery.status()).toBe(scenario.seed.expected_event.status_code);
    const firstPayload = await firstDelivery.json() as { alerts: { incident_id: string; deduplicated: boolean }[] };
    expect(firstPayload.alerts).toHaveLength(1);
    expect(firstPayload.alerts[0]).toMatchObject(scenario.expected_alert.first_delivery);
    expect(firstPayload.alerts[0].deduplicated).toBe(scenario.seed.expected_event.deduplicated);

    const duplicateDelivery = await request.post(`${apiUrl}/api/v1/webhooks/alertmanager`, {
      headers: { "X-Alertmanager-Token": webhookToken },
      data: { alerts: [alert] },
    });
    expect(duplicateDelivery.status()).toBe(202);
    const duplicatePayload = await duplicateDelivery.json() as {
      alerts: { incident_id: string; deduplicated: boolean; resolved: boolean }[];
    };
    expect(duplicatePayload.alerts).toHaveLength(1);
    expect(duplicatePayload.alerts[0]).toMatchObject({
      deduplicated: scenario.expected_alert.duplicate_delivery.deduplicated,
      resolved: scenario.expected_alert.duplicate_delivery.resolved,
    });
    expect(duplicatePayload.alerts[0].incident_id === firstPayload.alerts[0].incident_id)
      .toBe(scenario.expected_alert.duplicate_delivery.same_incident);

    const persistedIncidentResponse = await request.get(
      apiUrl + "/api/v1/incidents/" + firstPayload.alerts[0].incident_id,
      { headers: auth },
    );
    expect(persistedIncidentResponse.status()).toBe(200);
    const persistedIncident = await persistedIncidentResponse.json() as {
      id: string;
      title: string;
      status: string;
      severity: string;
      labels: Record<string, string>;
    };
    expect(persistedIncident.id).toBe(firstPayload.alerts[0].incident_id);
    expect(persistedIncident).toMatchObject(scenario.expected_incident);

    await connectToDemo(page);
    const incident = page.getByRole("listitem").filter({ hasText: scenario.title });
    await expect(incident).toBeVisible();
    const acceptedRequest = page.waitForResponse((response) =>
      response.request().method() === "POST" &&
      response.url().endsWith(`/api/v1/incidents/${firstPayload.alerts[0].incident_id}/investigations`),
    );
    await incident.getByRole("button", { name: "Investigate" }).click();
    const accepted = await acceptedRequest;
    expect(accepted.status()).toBe(202);
    const investigation = await accepted.json() as { id: string };
    await expect(page.getByLabel("Investigation events")).toContainText("completed", { timeout: 60_000 });
    await expect(page.getByRole("heading", { name: "Finding" })).toBeVisible();
    await expect(page.getByText("Insufficient evidence to confirm a root cause.")).toBeVisible();

    const persisted = await request.get(`${apiUrl}/api/v1/investigations/${investigation.id}`, { headers: auth });
    expect(persisted.status()).toBe(200);
    const investigationData = await persisted.json() as {
      status: string;
      tool_calls: number;
      finding: {
        status: string;
        observed_facts: { evidence_ids: string[] }[];
        recommended_actions: { rationale_evidence_ids: string[] }[];
        evidence: {
          id: string;
          tool: string;
          provenance: string;
        content: Record<string, unknown>;
        }[];
        hypotheses: {
          state: string;
          supporting_evidence_ids: string[];
          contradicting_evidence_ids: string[];
        }[];
      };
    };
    const expectedInvestigation = scenario.expected_investigation;
    expect(investigationData.status).toBe(expectedInvestigation.terminal_status);
    expect(investigationData.finding.status).toBe(expectedInvestigation.finding_status);
    expect(
      investigationData.finding.hypotheses.every(
        (hypothesis) => hypothesis.state === "insufficient_evidence",
      ),
    ).toBe(!expectedInvestigation.root_cause_confirmed);
    expect(investigationData.tool_calls).toBe(expectedInvestigation.tool_calls);
    expect(investigationData.finding.evidence.map((item) => item.tool).sort()).toEqual(
      [...expectedInvestigation.evidence_tools].sort(),
    );
    const evidenceIds = new Set(investigationData.finding.evidence.map((item) => item.id));
    expect(evidenceIds.size).toBe(investigationData.finding.evidence.length);
    const citationIds = [
      ...investigationData.finding.observed_facts.flatMap((fact) => fact.evidence_ids),
      ...investigationData.finding.hypotheses.flatMap((hypothesis) => [
        ...hypothesis.supporting_evidence_ids,
        ...hypothesis.contradicting_evidence_ids,
      ]),
      ...investigationData.finding.recommended_actions.flatMap(
        (recommendation) => recommendation.rationale_evidence_ids,
      ),
    ];
    expect(citationIds.length).toBeGreaterThan(0);
    for (const citationId of citationIds) expect(evidenceIds.has(citationId)).toBe(true);
    const citationCounts = new Map<string, number>();
    for (const evidenceId of citationIds) {
      citationCounts.set(evidenceId, (citationCounts.get(evidenceId) ?? 0) + 1);
    }
    for (const [evidenceId, expectedControls] of citationCounts) {
      const persistedEvidence = investigationData.finding.evidence.find(
        (item) => item.id === evidenceId,
      );
      expect(persistedEvidence).toBeTruthy();
      const citations = page.locator(
        '.evidence-links button[data-evidence-id="' + evidenceId + '"]',
      );
      await expect(citations).toHaveCount(expectedControls);
      for (let index = 0; index < expectedControls; index += 1) {
        const citation = citations.nth(index);
        await expect(citation).toBeVisible();
        await citation.click();
        const evidenceCard = page.locator("#finding-evidence-" + evidenceId);
        await expect(evidenceCard).toHaveCount(1);
        await expect(evidenceCard).toContainText(evidenceId);
        await expect(evidenceCard).toContainText(persistedEvidence!.tool);
        await expect(evidenceCard).toContainText(persistedEvidence!.provenance);
        const details = evidenceCard.locator("details");
        const detailsOpen = await details.evaluate((element) => (element as HTMLDetailsElement).open);
        if (!detailsOpen) await details.getByText("View evidence data").click();
        const renderedContent = await evidenceCard.locator("pre").textContent();
        expect(JSON.parse(renderedContent ?? "null")).toEqual(persistedEvidence!.content);
      }
    }
    const metricsEvidence = investigationData.finding.evidence.find((item) => item.tool === "query_metrics");
    const logsEvidence = investigationData.finding.evidence.find((item) => item.tool === "query_logs");
    expect(metricsEvidence?.content.available).toBe(expectedInvestigation.metrics_available);
    const metrics = metricsEvidence?.content.observation as {
      query?: string;
      results?: { value?: string }[];
    } | undefined;
    expect(metrics?.results?.length).toBeGreaterThanOrEqual(expectedInvestigation.minimum_metric_series);
    const metricSelector = Object.entries(expectedMetrics.labels)
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([name, value]) => `${name}=${JSON.stringify(value)}`)
      .join(",");
    expect(metrics?.query).toBe(
      `sum(rate(${expectedMetrics.name}{${metricSelector}}[5m]))`,
    );
    const metricRates = metrics?.results?.map((sample) => Number(sample.value)) ?? [];
    expect(
      metricRates.every(
        (value) => Number.isFinite(value) && value > expectedMetrics.rate_greater_than,
      ),
    ).toBe(true);
    expect(logsEvidence?.content.available).toBe(expectedInvestigation.logs_available);
    const entries = logsEvidence?.content.entries as { line?: string; labels?: string }[] | undefined;
    expect(expectedInvestigation.log_contains).toBe(scenario.expected_logs.contains);
    const matchingLog = entries?.find((entry) => entry.line?.includes(scenario.expected_logs.contains));
    expect(matchingLog).toBeTruthy();
    expect(JSON.parse(matchingLog?.labels ?? "{}")).toMatchObject(scenario.expected_logs.labels);
    await expect(page.locator(".evidence-card")).toHaveCount(3);
  }
});
