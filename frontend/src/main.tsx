import { FormEvent, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

type Incident = {
  id: string;
  title: string;
  status: string;
  severity: "info" | "warning" | "critical" | string;
  labels: Record<string, string>;
  created_at: string;
};
type GrafanaDashboard = { uid: string; title: string; href: string };
type KnowledgeSource = {
  id: string;
  title: string;
  source_uri: string | null;
  author: string | null;
  license: string | null;
  content_hash: string;
};
type KnowledgeChunk = {
  chunk_id: string;
  source_id: string;
  title: string;
  source_uri: string | null;
  author: string | null;
  license: string | null;
  heading: string | null;
  content: string;
  embedding_model: string;
  embedding_version: string;
  score: number;
};
type Investigation = {
  id: string;
  incident_id: string;
  status: string;
  tool_calls: number;
  finding: Finding | null;
};
type HistoryItem = Investigation & { created_at: string; completed_at: string | null };
type HistoryPage = {
  items: HistoryItem[];
  next_before_created_at: string | null;
  next_before_id: string | null;
};
type FindingEvidence = {
  id: string;
  tool: string;
  captured_at: string;
  provenance: string;
  content: unknown;
};
type Finding = {
  schema_version?: string;
  summary: string;
  status: string;
  observed_facts: { statement: string; evidence_ids: string[] }[];
  hypotheses: {
    id: string;
    statement: string;
    confidence: string;
    state: string;
    supporting_evidence_ids: string[];
    contradicting_evidence_ids: string[];
  }[];
  unknowns: string[];
  recommended_actions: { action: string; rationale_evidence_ids: string[]; advisory: true }[];
  evidence: FindingEvidence[];
};
type StreamEvent = { id: number; kind: string; data: Record<string, unknown> };
type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  status?: string;
  evidenceIds?: string[];
};
type ChatEvidence = {
  id: string;
  tool: string;
  provenance: string;
  captured_at: string;
  content: Record<string, unknown>;
};
type Cursor = { before_created_at: string; before_id: string };
type WorkspaceSession = { workspace: string; role: "viewer" | "responder" | "owner" };

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

function isWorkspaceSession(value: unknown): value is WorkspaceSession {
  if (typeof value !== "object" || value === null) return false;
  const session = value as Record<string, unknown>;
  return typeof session.workspace === "string" &&
    (session.role === "viewer" || session.role === "responder" || session.role === "owner");
}

function parseEventFrame(frame: string): StreamEvent | null {
  const lines = frame.split("\n");
  const id = lines.find((line) => line.startsWith("id: "))?.slice(4);
  const kind = lines.find((line) => line.startsWith("event: "))?.slice(7);
  const dataLines = lines.filter((line) => line.startsWith("data: ")).map((line) => line.slice(6));
  if (!id || !kind || dataLines.length === 0) return null;
  const numericId = Number(id);
  if (!Number.isSafeInteger(numericId) || numericId < 0) return null;
  try {
    const data: unknown = JSON.parse(dataLines.join("\n"));
    if (typeof data !== "object" || data === null || Array.isArray(data)) return null;
    return { id: numericId, kind, data: data as Record<string, unknown> };
  } catch {
    return null;
  }
}

type Theme = "light" | "dark";
const THEME_STORAGE_KEY = "incidentlens-theme";

function readTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    return saved === "light" || saved === "dark" ? saved : "dark";
  } catch {
    return "dark";
  }
}

function App() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [credentialInput, setCredentialInput] = useState("");
  const [bearerToken, setBearerToken] = useState<string | null>(null);
  const [session, setSession] = useState<WorkspaceSession | null>(null);
  const [credentialError, setCredentialError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);
  const credentialAttempt = useRef(0);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // The selected theme remains usable for this page even when storage is unavailable.
    }
  }, [theme]);

  function disconnect(message: string | null = null, expectedAttempt?: number) {
    if (expectedAttempt !== undefined && credentialAttempt.current !== expectedAttempt) return;
    credentialAttempt.current += 1;
    setBearerToken(null);
    setSession(null);
    setCredentialInput("");
    setCredentialError(message);
    setValidating(false);
  }

  async function connect(event: FormEvent) {
    event.preventDefault();
    const attempt = ++credentialAttempt.current;
    const candidate = credentialInput.trim();
    setBearerToken(null);
    setSession(null);
    setCredentialInput("");
    setCredentialError(null);
    if (!candidate) {
      setCredentialError("Enter a bearer credential to connect.");
      return;
    }
    setValidating(true);
    try {
      const response = await fetch(`${baseUrl}/api/v1/session`, {
        headers: { Authorization: `Bearer ${candidate}` },
      });
      if (!response.ok) throw new Error("Unable to verify bearer credential.");
      const payload: unknown = await response.json();
      if (!isWorkspaceSession(payload)) throw new Error("Unable to verify bearer credential.");
      if (attempt !== credentialAttempt.current) return;
      setSession(payload);
      setBearerToken(candidate);
    } catch {
      if (attempt === credentialAttempt.current) {
        setCredentialError("Unable to verify bearer credential. Check it and try again.");
      }
    } finally {
      if (attempt === credentialAttempt.current) setValidating(false);
    }
  }

  if (bearerToken && session) {
    const connectedAttempt = credentialAttempt.current;
    return <OperationsApp
      key={connectedAttempt}
      bearerToken={bearerToken}
      session={session}
      theme={theme}
      setTheme={setTheme}
      onDisconnect={() => disconnect()}
      onUnauthorized={() => disconnect("Your bearer credential is no longer valid. Enter it again.", connectedAttempt)}
    />;
  }

  return <main>
    <header>
      <p className="eyebrow">INCIDENTLENS · LOCAL DEMO MODE</p>
      <h1>Incident operations</h1>
      <p>Connect with a deployment-provided bearer credential to view its workspace.</p>
    </header>
    <section aria-labelledby="connect-heading">
      <h2 id="connect-heading">Connect to a workspace</h2>
      <form className="credential-form" aria-label="Workspace access" onSubmit={(event) => void connect(event)}>
        <label htmlFor="bearer-credential">Bearer credential
          <input
            id="bearer-credential"
            type="password"
            value={credentialInput}
            onChange={(event) => setCredentialInput(event.target.value)}
            autoComplete="off"
            spellCheck={false}
            aria-describedby="credential-help"
            required
          />
        </label>
        <p id="credential-help" className="muted">The credential stays in memory for this page and is checked before workspace data loads.</p>
        {credentialError && <p className="error" role="alert">{credentialError}</p>}
        <button type="submit" disabled={validating || !credentialInput.trim()}>{validating ? "Verifying…" : "Connect"}</button>
      </form>
    </section>
  </main>;
}

function OperationsApp({
  bearerToken,
  session,
  theme,
  setTheme,
  onDisconnect,
  onUnauthorized,
}: {
  bearerToken: string;
  session: WorkspaceSession;
  theme: Theme;
  setTheme: (theme: Theme) => void;
  onDisconnect: () => void;
  onUnauthorized: () => void;
}) {
  const [monitoringDashboard, setMonitoringDashboard] = useState<GrafanaDashboard | null>(null);
  const [monitoringUnavailable, setMonitoringUnavailable] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedIncident, setSelectedIncident] = useState<Incident | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [investigationDetailLoading, setInvestigationDetailLoading] = useState(false);
  const [investigationDetailError, setInvestigationDetailError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyCursor, setHistoryCursor] = useState<Cursor | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [streamState, setStreamState] = useState<"idle" | "connecting" | "connected" | "disconnected" | "complete">("idle");
  const [findingError, setFindingError] = useState<string | null>(null);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [citationEvidence, setCitationEvidence] = useState<Record<string, ChatEvidence | null>>({});
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [grafana, setGrafana] = useState<Record<string, GrafanaDashboard[] | null>>({});
  const [grafanaBusy, setGrafanaBusy] = useState<string | null>(null);
  const [knowledgeTitle, setKnowledgeTitle] = useState("");
  const [knowledgeContent, setKnowledgeContent] = useState("");
  const [knowledgeUri, setKnowledgeUri] = useState("");
  const [knowledgeAuthor, setKnowledgeAuthor] = useState("");
  const [knowledgeLicense, setKnowledgeLicense] = useState("");
  const [knowledgeSource, setKnowledgeSource] = useState<KnowledgeSource | null>(null);
  const [knowledgeIngestBusy, setKnowledgeIngestBusy] = useState(false);
  const [knowledgeIngestError, setKnowledgeIngestError] = useState<string | null>(null);
  const [knowledgeQuery, setKnowledgeQuery] = useState("");
  const [knowledgeResults, setKnowledgeResults] = useState<KnowledgeChunk[]>([]);
  const [knowledgeSearched, setKnowledgeSearched] = useState(false);
  const [knowledgeSearchBusy, setKnowledgeSearchBusy] = useState(false);
  const [knowledgeSearchError, setKnowledgeSearchError] = useState<string | null>(null);
  const stream = useRef<AbortController | null>(null);
  const chatStream = useRef<AbortController | null>(null);
  const knowledgeSearchStream = useRef<AbortController | null>(null);
  const knowledgeSubmission = useRef(false);
  const knowledgeSearchGeneration = useRef(0);
  const lastEventId = useRef(0);
  const lastChatEventId = useRef(0);
  const chatTurn = useRef<string | null>(null);
  const selectionGeneration = useRef(0);
  const historyRequestGeneration = useRef(0);
  const selectedIncidentId = useRef<string | null>(null);
  const activeInvestigationId = useRef<string | null>(null);
  const activeRequests = useRef(new Set<AbortController>());

  async function authorizedFetch(path: string, init?: RequestInit): Promise<Response> {
    const headers = new Headers(init?.headers);
    headers.set("Authorization", `Bearer ${bearerToken}`);
    if (init?.body !== undefined && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    const response = await fetch(`${baseUrl}${path}`, { ...init, headers });
    if (response.status === 401) {
      onUnauthorized();
      throw new Error("Request failed (401)");
    }
    return response;
  }

  async function api<T>(path: string, init?: RequestInit): Promise<T> {
    const controller = new AbortController();
    const externalSignal = init?.signal;
    const abortFromExternal = () => controller.abort();
    if (externalSignal?.aborted) controller.abort();
    else externalSignal?.addEventListener("abort", abortFromExternal, { once: true });
    activeRequests.current.add(controller);
    try {
      const response = await authorizedFetch(path, { ...init, signal: controller.signal });
      if (!response.ok) throw new Error(`Request failed (${response.status})`);
      return await response.json() as T;
    } finally {
      externalSignal?.removeEventListener("abort", abortFromExternal);
      activeRequests.current.delete(controller);
    }
  }

  async function refresh() {
    const generation = selectionGeneration.current;
    const incidentId = selectedIncidentId.current;
    setRefreshing(true);
    try {
      const rows = await api<Incident[]>("/api/v1/incidents?limit=100");
      setIncidents(rows);
      setError(null);
      if (incidentId && generation === selectionGeneration.current && selectedIncidentId.current === incidentId) {
        const current = rows.find((incident) => incident.id === incidentId);
        if (current) setSelectedIncident(current);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load incidents");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  useEffect(() => {
    void api<{ dashboard: GrafanaDashboard }>("/api/v1/monitoring/dashboard")
      .then((result) => setMonitoringDashboard(result.dashboard))
      .catch(() => setMonitoringUnavailable(true));
    void refresh();
    return () => {
      selectionGeneration.current += 1;
      activeInvestigationId.current = null;
      selectedIncidentId.current = null;
      stream.current?.abort();
      chatStream.current?.abort();
      knowledgeSearchStream.current?.abort();
      activeRequests.current.forEach((controller) => controller.abort());
      activeRequests.current.clear();
    };
  }, []);

  const canRespond = session.role === "responder" || session.role === "owner";
  const canManageKnowledge = session.role === "owner";

  const visibleIncidents = incidents.filter((incident) => {
    const matchesSearch = incident.title.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase());
    return matchesSearch && (statusFilter === "all" || incident.status === statusFilter) && (severityFilter === "all" || incident.severity === severityFilter);
  });

  async function loadHistory(incidentId: string, cursor?: Cursor, append = false) {
    const selection = selectionGeneration.current;
    const request = ++historyRequestGeneration.current;
    if (append) setHistoryBusy(true);
    else {
      setHistoryLoading(true);
      setHistoryError(null);
    }
    try {
      const params = new URLSearchParams({ limit: "20" });
      if (cursor) {
        params.set("before_created_at", cursor.before_created_at);
        params.set("before_id", cursor.before_id);
      }
      const page = await api<HistoryPage>(`/api/v1/incidents/${incidentId}/investigations?${params}`);
      if (selection !== selectionGeneration.current || selectedIncidentId.current !== incidentId || request !== historyRequestGeneration.current) return;
      setHistory((current) => {
        const combined = append ? [...current, ...page.items] : page.items;
        return combined.filter((item, index, rows) => rows.findIndex((row) => row.id === item.id) === index);
      });
      setHistoryCursor(page.next_before_created_at && page.next_before_id
        ? { before_created_at: page.next_before_created_at, before_id: page.next_before_id }
        : null);
    } catch (err) {
      if (selection === selectionGeneration.current && selectedIncidentId.current === incidentId && request === historyRequestGeneration.current) {
        setHistoryError(err instanceof Error ? err.message : "Unable to load investigation history");
      }
    } finally {
      if (selection === selectionGeneration.current && request === historyRequestGeneration.current) {
        setHistoryLoading(false);
        setHistoryBusy(false);
      }
    }
  }

  async function openIncident(incident: Incident) {
    const generation = ++selectionGeneration.current;
    historyRequestGeneration.current += 1;
    selectedIncidentId.current = incident.id;
    activeInvestigationId.current = null;
    stream.current?.abort();
    chatStream.current?.abort();
    chatTurn.current = null;
    setChatBusy(false);
    setInvestigation(null);
    setInvestigationDetailLoading(false);
    setInvestigationDetailError(null);
    setEvents([]);
    setStreamState("idle");
    setSelectedIncident(incident);
    setDetailLoading(true);
    setDetailError(null);
    setFindingError(null);
    setHistory([]);
    setHistoryCursor(null);
    setHistoryLoading(false);
    setHistoryBusy(false);
    try {
      const detail = await api<Incident>(`/api/v1/incidents/${incident.id}`);
      if (generation !== selectionGeneration.current || selectedIncidentId.current !== incident.id) return;
      setSelectedIncident(detail);
      await loadHistory(detail.id);
    } catch (err) {
      if (generation === selectionGeneration.current && selectedIncidentId.current === incident.id) {
        setDetailError(err instanceof Error ? err.message : "Unable to load incident details");
      }
    } finally {
      if (generation === selectionGeneration.current) setDetailLoading(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    try {
      await api<Incident>("/api/v1/incidents", { method: "POST", body: JSON.stringify({ title: title.trim(), severity: "warning" }) });
      setTitle("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create incident");
    }
  }

  async function fetchInvestigation(id: string, generation: number) {
    const detail = await api<Investigation>(`/api/v1/investigations/${id}`);
    if (generation !== selectionGeneration.current || activeInvestigationId.current !== id) return null;
    setInvestigation(detail);
    setInvestigationDetailError(null);
    return detail;
  }

  async function retryInvestigationDetail() {
    const id = activeInvestigationId.current;
    const generation = selectionGeneration.current;
    if (!id || investigationDetailLoading) return;
    setInvestigationDetailLoading(true);
    setInvestigationDetailError(null);
    try {
      const detail = await fetchInvestigation(id, generation);
      if (detail && generation === selectionGeneration.current && activeInvestigationId.current === id) {
        void connectEvents(detail, generation);
      }
    } catch (err) {
      if (generation === selectionGeneration.current && activeInvestigationId.current === id) {
        setInvestigationDetailError(err instanceof Error ? err.message : "Unable to load investigation details");
      }
    } finally {
      if (generation === selectionGeneration.current && activeInvestigationId.current === id) {
        setInvestigationDetailLoading(false);
      }
    }
  }

  async function connectEvents(item: Investigation, generation = selectionGeneration.current) {
    if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
    stream.current?.abort();
    const controller = new AbortController();
    stream.current = controller;
    setStreamState("connecting");
    try {
      const response = await authorizedFetch(`/api/v1/investigations/${item.id}/events`, {
        headers: { "Last-Event-ID": String(lastEventId.current) },
        signal: controller.signal,
      });
      if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
      if (!response.ok || !response.body) throw new Error(`Event stream failed (${response.status})`);
      setStreamState("connected");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!controller.signal.aborted) {
        const next = await reader.read();
        if (next.done) break;
        if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
        buffer += decoder.decode(next.value, { stream: true }).replaceAll("\r\n", "\n");
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          const event = parseEventFrame(frame);
          if (!event || event.id <= lastEventId.current) continue;
          if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
          lastEventId.current = event.id;
          setEvents((current) => {
            if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id || current.some((existing) => existing.id === event.id)) return current;
            return [...current, event].sort((left, right) => left.id - right.id);
          });
          if (event.kind === "completed" || event.kind === "failed") {
            try {
              const current = await fetchInvestigation(item.id, generation);
              if (current && generation === selectionGeneration.current && activeInvestigationId.current === item.id) {
                void loadHistory(item.incident_id);
              }
            } catch (err) {
              if (generation === selectionGeneration.current && activeInvestigationId.current === item.id) {
                setFindingError(err instanceof Error ? err.message : "Unable to load finding details");
              }
            }
            if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
            setStreamState("complete");
            controller.abort();
            break;
          }
        }
      }
      if (!controller.signal.aborted && generation === selectionGeneration.current && activeInvestigationId.current === item.id) setStreamState("disconnected");
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
      setStreamState("disconnected");
      setFindingError(err instanceof Error ? err.message : "Live updates disconnected");
    }
  }

  async function openInvestigation(id: string) {
    const generation = ++selectionGeneration.current;
    historyRequestGeneration.current += 1;
    activeInvestigationId.current = id;
    stream.current?.abort();
    chatStream.current?.abort();
    chatTurn.current = null;
    lastEventId.current = 0;
    setEvents([]);
    setStreamState("idle");
    setInvestigation(null);
    setInvestigationDetailLoading(true);
    setInvestigationDetailError(null);
    setChat([]);
    setChatBusy(false);
    setCitationEvidence({});
    setChatInput("");
    setFindingError(null);
    chatTurn.current = null;
    lastChatEventId.current = 0;
    try {
      const detail = await fetchInvestigation(id, generation);
      if (detail && generation === selectionGeneration.current && activeInvestigationId.current === id) {
        // Replay the persisted timeline after opening an investigation from history.
        void connectEvents(detail, generation);
      }
    } catch (err) {
      if (generation === selectionGeneration.current && activeInvestigationId.current === id) {
        setInvestigationDetailError(err instanceof Error ? err.message : "Unable to load investigation details");
      }
    } finally {
      if (generation === selectionGeneration.current && activeInvestigationId.current === id) {
        setInvestigationDetailLoading(false);
      }
    }
  }

  async function investigate(incident: Incident) {
    const requestGeneration = ++selectionGeneration.current;
    historyRequestGeneration.current += 1;
    selectedIncidentId.current = incident.id;
    activeInvestigationId.current = null;
    stream.current?.abort();
    chatStream.current?.abort();
    chatTurn.current = null;
    setInvestigation(null);
    setInvestigationDetailLoading(false);
    setInvestigationDetailError(null);
    setEvents([]);
    setChat([]);
    setChatBusy(false);
    setCitationEvidence({});
    setSelectedIncident(incident);
    setDetailLoading(false);
    setDetailError(null);
    setHistoryError(null);
    setHistoryLoading(false);
    setHistoryBusy(false);
    try {
      const item = await api<Investigation>(`/api/v1/incidents/${incident.id}/investigations`, { method: "POST" });
      if (requestGeneration !== selectionGeneration.current || selectedIncidentId.current !== incident.id) return;
      const generation = ++selectionGeneration.current;
      activeInvestigationId.current = item.id;
      setSelectedIncident(incident);
      chatStream.current?.abort();
      setChat([]);
      setCitationEvidence({});
      chatTurn.current = null;
      lastChatEventId.current = 0;
      lastEventId.current = 0;
      setEvents([]);
      setFindingError(null);
      setStreamState("idle");
      setInvestigation(item);
      void loadHistory(incident.id);
      void connectEvents(item, generation);
    } catch (err) {
      if (requestGeneration === selectionGeneration.current) setError(err instanceof Error ? err.message : "Unable to start investigation");
    }
  }

  function pauseEvents() {
    stream.current?.abort();
    setStreamState("disconnected");
  }

  async function connectChat(item: Investigation, turnId: string, generation = selectionGeneration.current) {
    if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
    chatStream.current?.abort();
    const controller = new AbortController();
    chatStream.current = controller;
    const requestHeaders: Record<string, string> = {};
    if (lastChatEventId.current) requestHeaders["Last-Event-ID"] = String(lastChatEventId.current);
    const response = await authorizedFetch(`/api/v1/investigations/${item.id}/chat/turns/${turnId}/events`, {
      headers: requestHeaders,
      signal: controller.signal,
    });
    if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
    if (!response.ok || !response.body) throw new Error(`Chat stream failed (${response.status})`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (!controller.signal.aborted) {
      const next = await reader.read();
      if (next.done) break;
        if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
      buffer += decoder.decode(next.value, { stream: true }).replaceAll("\r\n", "\n");
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const id = frame.match(/^id: (\d+)$/m)?.[1];
        const data = frame.split("\n").filter((line) => line.startsWith("data: ")).map((line) => line.slice(6)).join("\n");
        const kind = frame.match(/^event: (.*)$/m)?.[1];
        if (!id || !data || !kind || Number(id) <= lastChatEventId.current) continue;
        if (generation !== selectionGeneration.current || activeInvestigationId.current !== item.id) return;
        lastChatEventId.current = Number(id);
        const payload = JSON.parse(data) as { text?: string; code?: string; evidence_ids?: string[] };
        if (kind === "completed" && payload.evidence_ids?.length) {
          const ids = payload.evidence_ids;
          setCitationEvidence((current) => generation !== selectionGeneration.current || activeInvestigationId.current !== item.id
            ? current
            : ({ ...current, ...Object.fromEntries(ids.map((evidenceId) => [evidenceId, current[evidenceId] ?? null])) }));
          void Promise.all(ids.map(async (evidenceId) => {
            try { return [evidenceId, await api<ChatEvidence>(`/api/v1/investigations/${item.id}/chat/evidence/${evidenceId}`)] as const; }
            catch { return [evidenceId, null] as const; }
          })).then((rows) => {
            if (generation === selectionGeneration.current && activeInvestigationId.current === item.id) {
              setCitationEvidence((current) => generation !== selectionGeneration.current || activeInvestigationId.current !== item.id
                ? current
                : ({ ...current, ...Object.fromEntries(rows) }));
            }
          });
        }
        setChat((current) => generation !== selectionGeneration.current || activeInvestigationId.current !== item.id
          ? current
          : current.map((message) => message.id !== turnId ? message : kind === "delta" ? { ...message, text: message.text + (payload.text ?? ""), status: "streaming" } : kind === "completed" ? { ...message, text: payload.text ?? message.text, evidenceIds: payload.evidence_ids ?? [], status: "completed" } : kind === "failed" ? { ...message, text: "", status: `failed: ${payload.code ?? "generation_failed"}` } : message));
        if (kind === "completed" || kind === "failed") { setChatBusy(false); return; }
      }
    }
    if (generation === selectionGeneration.current && activeInvestigationId.current === item.id) setChatBusy(false);
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    if (!investigation || !chatInput.trim() || chatBusy) return;
    const generation = selectionGeneration.current;
    const investigationId = investigation.id;
    const message = chatInput;
    const clientTurnId = typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    setChatInput("");
    setChatBusy(true);
    setChat((current) => generation === selectionGeneration.current && activeInvestigationId.current === investigationId
      ? [...current, { id: `user-${clientTurnId}`, role: "user", text: message }, { id: clientTurnId, role: "assistant", text: "", status: "queued" }]
      : current);
    try {
      const accepted = await api<{ id: string }>(`/api/v1/investigations/${investigation.id}/chat/turns`, { method: "POST", body: JSON.stringify({ client_turn_id: clientTurnId, message }) });
      if (generation !== selectionGeneration.current || activeInvestigationId.current !== investigationId) return;
      chatTurn.current = accepted.id;
      lastChatEventId.current = 0;
      setChat((current) => generation === selectionGeneration.current && activeInvestigationId.current === investigationId
        ? current.map((item) => item.id === clientTurnId ? { ...item, id: accepted.id } : item)
        : current);
      await connectChat(investigation, accepted.id, generation);
    } catch {
      if (generation !== selectionGeneration.current || activeInvestigationId.current !== investigationId) return;
      setChatBusy(false);
      setChat((current) => generation !== selectionGeneration.current || activeInvestigationId.current !== investigationId
        ? current
        : current.map((item) => item.id === clientTurnId ? { ...item, status: "Unable to connect. Use Reconnect to resume." } : item));
    }
  }

  function reconnectChat() {
    if (investigation && chatTurn.current) {
      const generation = selectionGeneration.current;
      setChatBusy(true);
      void connectChat(investigation, chatTurn.current, generation).catch(() => {
        if (generation === selectionGeneration.current && activeInvestigationId.current === investigation.id) setChatBusy(false);
      });
    }
  }

  function closeIncidentDetails() {
    selectionGeneration.current += 1;
    historyRequestGeneration.current += 1;
    selectedIncidentId.current = null;
    activeInvestigationId.current = null;
    stream.current?.abort();
    chatStream.current?.abort();
    chatTurn.current = null;
    setSelectedIncident(null);
    setInvestigation(null);
    setInvestigationDetailLoading(false);
    setInvestigationDetailError(null);
    setEvents([]);
    setHistory([]);
    setHistoryCursor(null);
    setChat([]);
    setChatBusy(false);
    setCitationEvidence({});
    setStreamState("idle");
  }

  async function resolve(incident: Incident) {
    const generation = selectionGeneration.current;
    const incidentId = incident.id;
    try {
      const updated = await api<Incident>(`/api/v1/incidents/${incident.id}/resolve`, { method: "POST" });
      if (generation === selectionGeneration.current && selectedIncidentId.current === incidentId) setSelectedIncident(updated);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to resolve incident");
    }
  }

  async function findGrafana(incident: Incident) {
    setGrafanaBusy(incident.id);
    try {
      const response = await api<{ dashboards: GrafanaDashboard[] }>(`/api/v1/incidents/${incident.id}/grafana/dashboards?q=${encodeURIComponent(incident.title)}`);
      setGrafana((current) => ({ ...current, [incident.id]: response.dashboards }));
    } catch {
      setGrafana((current) => ({ ...current, [incident.id]: [] }));
    } finally {
      setGrafanaBusy(null);
    }
  }

  function knowledgeInputError(): string | null {
    const titleLength = Array.from(knowledgeTitle).length;
    const contentLength = Array.from(knowledgeContent).length;
    const uriLength = Array.from(knowledgeUri).length;
    const authorLength = Array.from(knowledgeAuthor).length;
    const licenseLength = Array.from(knowledgeLicense).length;
    if (!knowledgeTitle.trim() || titleLength > 240) return "Title must contain 1 to 240 characters.";
    if (!knowledgeContent.trim() || contentLength > 500_000 || new TextEncoder().encode(knowledgeContent).length > 500_000) {
      return "Content must contain 1 to 500,000 characters and no more than 500,000 UTF-8 bytes.";
    }
    if (uriLength > 2048 || knowledgeUri.includes("\0")) return "Source URI must be at most 2,048 characters.";
    if (authorLength > 240 || knowledgeAuthor.includes("\0")) return "Author must be at most 240 characters.";
    if (licenseLength > 120 || knowledgeLicense.includes("\0")) return "License must be at most 120 characters.";
    return null;
  }

  function friendlyKnowledgeError(error: unknown, operation: "ingest" | "search"): string {
    const message = error instanceof Error ? error.message : "";
    const status = Number(message.match(/Request failed \((\d+)\)/)?.[1]);
    if (status === 413) return "The document exceeds the server size limit. Reduce its size and try again.";
    if (status === 422) return operation === "ingest"
      ? "The source was rejected. Check that it contains valid plain Markdown or text and try again."
      : "The search query was rejected. Use 1 to 1,000 characters and try again.";
    if (status === 429) return "This workspace has reached its request limit. Wait briefly, then retry.";
    if (status === 502 || status === 503) return "The knowledge provider is unavailable. Check its configuration and retry.";
    return `Could not ${operation === "ingest" ? "save the source" : "search knowledge"}. Your input is still available; check the connection and retry.`;
  }

  async function ingestKnowledge() {
    if (knowledgeSubmission.current) return;
    const invalid = knowledgeInputError();
    if (invalid) {
      setKnowledgeIngestError(invalid);
      return;
    }
    knowledgeSubmission.current = true;
    setKnowledgeIngestBusy(true);
    setKnowledgeIngestError(null);
    try {
      const source = await api<KnowledgeSource>("/api/v1/knowledge/sources", {
        method: "POST",
        body: JSON.stringify({
          title: knowledgeTitle.trim(),
          content: knowledgeContent,
          source_uri: knowledgeUri.trim() || null,
          author: knowledgeAuthor.trim() || null,
          license: knowledgeLicense.trim() || null,
        }),
      });
      setKnowledgeSource(source);
    } catch (err) {
      setKnowledgeIngestError(friendlyKnowledgeError(err, "ingest"));
    } finally {
      knowledgeSubmission.current = false;
      setKnowledgeIngestBusy(false);
    }
  }

  function updateKnowledgeQuery(value: string) {
    setKnowledgeQuery(value);
    knowledgeSearchGeneration.current += 1;
    knowledgeSearchStream.current?.abort();
    knowledgeSearchStream.current = null;
    setKnowledgeResults([]);
    setKnowledgeSearched(false);
    setKnowledgeSearchError(null);
    setKnowledgeSearchBusy(false);
  }

  async function searchKnowledge() {
    const query = knowledgeQuery.trim();
    const queryLength = Array.from(query).length;
    if (!queryLength || queryLength > 1000) {
      setKnowledgeResults([]);
      setKnowledgeSearched(false);
      setKnowledgeSearchError("Search query must contain 1 to 1,000 characters.");
      return;
    }
    const generation = ++knowledgeSearchGeneration.current;
    knowledgeSearchStream.current?.abort();
    const controller = new AbortController();
    knowledgeSearchStream.current = controller;
    setKnowledgeSearchBusy(true);
    setKnowledgeSearched(false);
    setKnowledgeSearchError(null);
    setKnowledgeResults([]);
    try {
      const rows = await api<KnowledgeChunk[]>(`/api/v1/knowledge/search?q=${encodeURIComponent(query)}&top_k=5`, { signal: controller.signal });
      if (generation !== knowledgeSearchGeneration.current || controller.signal.aborted) return;
      setKnowledgeResults(rows);
      setKnowledgeSearched(true);
    } catch (err) {
      if (generation !== knowledgeSearchGeneration.current || controller.signal.aborted) return;
      setKnowledgeSearchError(friendlyKnowledgeError(err, "search"));
    } finally {
      if (generation === knowledgeSearchGeneration.current) setKnowledgeSearchBusy(false);
    }
  }

  function reconnect() {
    if (investigation) void connectEvents(investigation);
  }

  function citeEvidence(id: string) {
    document.getElementById(`finding-evidence-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  return (
    <main>
      <header>
        <p className="eyebrow">INCIDENTLENS · LOCAL DEMO MODE</p>
        <h1>Incident operations</h1>
        <p>Evidence-backed investigations. Demo telemetry is clearly labeled.</p>
        <p className="workspace-identity" role="status">Workspace: <strong>{session.workspace}</strong> · Role: <strong>{session.role}</strong></p>
        {monitoringDashboard && <p><a className="monitoring-dashboard-link" href={monitoringDashboard.href} target="_blank" rel="noreferrer">IncidentLens self-monitoring dashboard</a></p>}
        {monitoringUnavailable && <p className="muted" role="status">Self-monitoring dashboard is not configured for this workspace.</p>}
        <div className="theme-controls" role="group" aria-label="Color theme">
          <button type="button" className="secondary" aria-pressed={theme === "light"} onClick={() => setTheme("light")}>Light</button>
          <button type="button" className="secondary" aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}>Dark</button>
        </div>
        <nav className="product-nav" aria-label="Incident operations sections"><a href="#incidents-heading">Incidents</a><a href="#knowledge-heading">Knowledge and runbooks</a></nav>
        <button type="button" className="secondary credential-disconnect" onClick={onDisconnect}>Disconnect</button>
      </header>
      <section aria-labelledby="incidents-heading">
        <div className="section-heading">
          <div><h2 id="incidents-heading">Incidents</h2><p className="muted">Showing up to 100 most recent incidents in this workspace.</p></div>
          <button type="button" onClick={() => void refresh()} disabled={refreshing}>{refreshing ? "Refreshing…" : "Refresh incidents"}</button>
        </div>
        {canRespond && <form className="create-form" onSubmit={(event) => void submit(event)}>
          <label htmlFor="new-incident">New incident<input id="new-incident" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Describe the incident" /></label>
          <button type="submit" disabled={!title.trim()}>Create</button>
        </form>}
        {error && <p role="alert" className="error">{error} <button onClick={() => void refresh()}>Retry</button></p>}
        {loading ? <p role="status" aria-busy="true">Loading incidents…</p> : error && incidents.length === 0 ? null : incidents.length === 0 ? <p role="status" className="empty">No incidents yet.</p> : <>
          <div className="filters" aria-label="Incident filters">
            <label htmlFor="incident-search">Search incidents<input id="incident-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search by title" /></label>
            <div className="filter-field"><label htmlFor="status-filter">Status</label><select id="status-filter" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option><option value="open">Open</option><option value="resolved">Resolved</option></select></div>
            <div className="filter-field"><label htmlFor="severity-filter">Severity</label><select id="severity-filter" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}><option value="all">All severities</option><option value="info">Info</option><option value="warning">Warning</option><option value="critical">Critical</option></select></div>
            <button type="button" className="secondary" onClick={() => { setSearch(""); setStatusFilter("all"); setSeverityFilter("all"); }}>Clear filters</button>
          </div>
          {visibleIncidents.length === 0 ? <p role="status" className="empty">No incidents match these filters.</p> : <ul className="incident-list">{visibleIncidents.map((incident) => <li key={incident.id} className="incident-row">
            <div className="incident-summary"><strong>{incident.title}</strong><span>{incident.severity} · {incident.status}</span>{grafana[incident.id] && <div aria-label="Grafana dashboards">{grafana[incident.id]?.map((dashboard) => <a key={dashboard.uid} href={dashboard.href} target="_blank" rel="noreferrer">{dashboard.title}</a>)}</div>}</div>
            <div className="actions"><button className="secondary" onClick={() => void openIncident(incident)}>Details</button><button onClick={() => void findGrafana(incident)} disabled={grafanaBusy === incident.id}>{grafanaBusy === incident.id ? "Searching…" : "Grafana dashboards"}</button>{canRespond && <><button onClick={() => void investigate(incident)}>Investigate</button>{incident.status !== "resolved" && <button className="danger" onClick={() => void resolve(incident)}>Resolve</button>}</>}</div>
          </li>)}</ul>}
        </>}
        {detailLoading && <p role="status" aria-busy="true">Loading incident details…</p>}
        {detailError && <p role="alert" className="error">{detailError} <button onClick={() => selectedIncident && void openIncident(selectedIncident)}>Retry details</button></p>}
        {selectedIncident && !detailLoading && !detailError && <aside className="incident-detail" aria-label="Incident details" aria-labelledby="incident-detail-heading">
          <div className="section-heading"><div><p className="eyebrow">INCIDENT DETAIL</p><h3 id="incident-detail-heading">{selectedIncident.title}</h3></div><button type="button" className="secondary" onClick={closeIncidentDetails}>Close details</button></div>
          <dl><div><dt>Status</dt><dd>{selectedIncident.status}</dd></div><div><dt>Severity</dt><dd>{selectedIncident.severity}</dd></div><div><dt>Created</dt><dd><time dateTime={selectedIncident.created_at}>{new Date(selectedIncident.created_at).toLocaleString()}</time></dd></div><div><dt>Labels</dt><dd>{Object.keys(selectedIncident.labels).length ? Object.entries(selectedIncident.labels).map(([key, value]) => <span key={key} className="label-chip">{key}: {value}</span>) : "No labels"}</dd></div></dl>
          {canRespond && selectedIncident.status !== "resolved" && <button className="danger" onClick={() => void resolve(selectedIncident)}>Resolve incident</button>}
          <section className="history-panel" aria-labelledby="history-heading">
            <div className="section-heading"><div><h4 id="history-heading">Investigation history</h4><p className="muted">Persisted investigations for this incident.</p></div></div>
            {historyLoading ? <p role="status" aria-busy="true">Loading investigation history…</p> : historyError ? <p role="alert" className="error">{historyError} <button onClick={() => void loadHistory(selectedIncident.id)}>Retry history</button></p> : history.length === 0 ? <p role="status" className="empty">No investigations have been recorded.</p> : <ul className="history-list">{history.map((item) => <li key={item.id} className="history-row">
              <div><strong>{item.status}</strong><span>Started <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></span>{item.completed_at && <span>Completed <time dateTime={item.completed_at}>{new Date(item.completed_at).toLocaleString()}</time></span>}<span>{item.tool_calls} evidence tool call{item.tool_calls === 1 ? "" : "s"}</span></div>
              <button type="button" className="secondary" onClick={() => void openInvestigation(item.id)}>Open investigation {item.id.slice(0, 8)}</button>
            </li>)}</ul>}
            {historyCursor && <button type="button" className="secondary" disabled={historyBusy} onClick={() => void loadHistory(selectedIncident.id, historyCursor, true)}>{historyBusy ? "Loading older investigations…" : "Load older investigations"}</button>}
          </section>
        </aside>}
      </section>
      <section aria-labelledby="knowledge-heading">
        <div className="section-heading"><div><h2 id="knowledge-heading">Knowledge and runbooks</h2><p className="muted">Add workspace runbooks and search persisted knowledge used by investigations.</p></div></div>
        {canManageKnowledge ? <form className="knowledge-form" aria-label="Add a knowledge source" onSubmit={(event) => { event.preventDefault(); void ingestKnowledge(); }}>
          <label htmlFor="knowledge-title">Source title<input id="knowledge-title" value={knowledgeTitle} onChange={(event) => { setKnowledgeTitle(event.target.value); setKnowledgeIngestError(null); }} required aria-invalid={Boolean(knowledgeIngestError && !knowledgeTitle.trim())} /></label>
          <label htmlFor="knowledge-content">Runbook content<textarea id="knowledge-content" value={knowledgeContent} onChange={(event) => { setKnowledgeContent(event.target.value); setKnowledgeIngestError(null); }} rows={7} required aria-describedby="knowledge-content-help" /></label>
          <p id="knowledge-content-help" className="muted">Plain text or Markdown, up to 500,000 characters and bytes. Content is indexed for this workspace.</p>
          <div className="knowledge-metadata">
            <label htmlFor="knowledge-uri">Source URI (optional)<input id="knowledge-uri" value={knowledgeUri} onChange={(event) => { setKnowledgeUri(event.target.value); setKnowledgeIngestError(null); }} /></label>
            <label htmlFor="knowledge-author">Author (optional)<input id="knowledge-author" value={knowledgeAuthor} onChange={(event) => { setKnowledgeAuthor(event.target.value); setKnowledgeIngestError(null); }} /></label>
            <label htmlFor="knowledge-license">License (optional)<input id="knowledge-license" value={knowledgeLicense} onChange={(event) => { setKnowledgeLicense(event.target.value); setKnowledgeIngestError(null); }} /></label>
          </div>
          {knowledgeIngestError && <p role="alert" className="error">{knowledgeIngestError} <button type="button" className="secondary" onClick={() => void ingestKnowledge()} disabled={knowledgeIngestBusy || Boolean(knowledgeInputError())}>Retry save</button></p>}
          <button type="submit" disabled={knowledgeIngestBusy || Boolean(knowledgeInputError())}>{knowledgeIngestBusy ? "Indexing source…" : "Add runbook"}</button>
          {knowledgeIngestBusy && <p role="status" aria-busy="true">Saving and indexing source…</p>}
          {knowledgeSource && <div role="status" className="knowledge-source-result"><strong>Source indexed: {knowledgeSource.title}</strong><dl><div><dt>Source ID</dt><dd>{knowledgeSource.id}</dd></div><div><dt>Content hash</dt><dd>{knowledgeSource.content_hash}</dd></div><div><dt>URI</dt><dd>{knowledgeSource.source_uri ?? "Not provided"}</dd></div><div><dt>Author / license</dt><dd>{knowledgeSource.author ?? "Unknown"} · {knowledgeSource.license ?? "Unspecified"}</dd></div></dl></div>}
        </form> : <p className="muted" role="status">Only workspace owners can add or replace runbooks.</p>}
        <form className="knowledge-search" aria-label="Search workspace knowledge" onSubmit={(event) => { event.preventDefault(); void searchKnowledge(); }}>
          <label htmlFor="knowledge-query">Search runbooks and knowledge<input id="knowledge-query" type="search" value={knowledgeQuery} onChange={(event) => updateKnowledgeQuery(event.target.value)} required /></label>
          <button type="submit" disabled={knowledgeSearchBusy || !knowledgeQuery.trim() || Array.from(knowledgeQuery).length > 1000}>{knowledgeSearchBusy ? "Searching…" : "Search knowledge"}</button>
        </form>
        {knowledgeSearchBusy && <p role="status" aria-busy="true">Searching this workspace…</p>}
        {knowledgeSearchError && <p role="alert" className="error">{knowledgeSearchError} <button type="button" className="secondary" onClick={() => void searchKnowledge()} disabled={knowledgeSearchBusy || !knowledgeQuery.trim()}>Retry search</button></p>}
        {knowledgeSearched && knowledgeResults.length === 0 && <p role="status" className="empty">No matching knowledge was found in this workspace.</p>}
        {knowledgeResults.length > 0 && <ol className="knowledge-results" aria-label="Knowledge search results">{knowledgeResults.map((result) => <li key={result.chunk_id} className="knowledge-result">
          <div><h3>{result.title}</h3>{result.heading && <h4>{result.heading}</h4>}<p className="knowledge-content">{result.content}</p><dl><div><dt>Source</dt><dd>{result.source_uri ?? result.source_id}</dd></div><div><dt>Author / license</dt><dd>{result.author ?? "Unknown"} · {result.license ?? "Unspecified"}</dd></div><div><dt>Relevance score</dt><dd>{result.score.toFixed(3)}</dd></div><div><dt>Embedding</dt><dd>{result.embedding_model} · {result.embedding_version}</dd></div></dl></div>
        </li>)}</ol>}
      </section>
      {investigationDetailLoading && <p role="status" aria-busy="true">Loading investigation details…</p>}
      {investigationDetailError && <p role="alert" className="error">Unable to load investigation details: {investigationDetailError} <button type="button" onClick={() => void retryInvestigationDetail()} disabled={investigationDetailLoading}>Retry investigation details</button></p>}
      {investigation && <section className="investigation-panel" aria-labelledby="investigation-heading">
        <div className="section-heading"><div><p className="eyebrow">INVESTIGATION</p><h2 id="investigation-heading">Investigation {investigation.id.slice(0, 8)}</h2><p>Incident status: {investigation.status}; {investigation.tool_calls} evidence tool call{investigation.tool_calls === 1 ? "" : "s"}.</p></div>
          <div className="actions"><button type="button" className="secondary" onClick={pauseEvents} disabled={streamState === "disconnected"}>Pause live updates</button><button type="button" onClick={reconnect} disabled={streamState === "connected" || streamState === "connecting"}>{streamState === "connecting" ? "Connecting…" : "Reconnect event stream"}</button></div>
        </div>
        <p role="status" aria-live="polite" className={`stream-state stream-${streamState}`}>{streamState === "connected" ? "Live updates connected" : streamState === "connecting" ? "Connecting to live updates…" : streamState === "complete" ? "Investigation finished; event history is available" : streamState === "disconnected" ? "Live updates disconnected" : "Live updates not connected"}</p>
        {findingError && <p role="alert" className="error">{findingError} <button type="button" onClick={reconnect}>Retry live updates</button></p>}
        <ol aria-label="Investigation events" className="event-list">{events.map((event) => <li key={event.id} data-event-id={event.id}><span className="event-kind">{event.kind}</span><span>{typeof event.data.message === "string" ? event.data.message : typeof event.data.summary === "string" ? event.data.summary : typeof event.data.reason === "string" ? event.data.reason : JSON.stringify(event.data)}</span><time>Event {event.id}</time></li>)}</ol>
        {investigation.status === "queued" || investigation.status === "running" ? <p role="status" aria-busy="true">Investigation is gathering evidence…</p> : investigation.finding ? <FindingView finding={investigation.finding} onCite={citeEvidence} /> : <p role="status">No structured finding is available for this investigation.</p>}
        {investigation && <>
          <h3>Investigation chat</h3>
          <div className="chat" aria-live="polite">{chat.map((item) => <article key={item.id} data-role={item.role}><strong>{item.role === "user" ? "You" : "IncidentLens"}</strong><p>{item.text}</p>{item.status && item.status !== "completed" && <small>{item.status}</small>}{item.evidenceIds?.map((id) => <a key={id} href={`#evidence-${id}`}>Evidence {id.slice(0, 8)}</a>)}</article>)}</div>
          {Object.keys(citationEvidence).length > 0 && <div aria-label="Chat citation details" className="chat">{Object.entries(citationEvidence).map(([id, evidence]) => <article key={id} id={`evidence-${id}`}><strong>Evidence {id.slice(0, 8)}</strong>{evidence ? <><p>{evidence.tool} · {evidence.provenance}</p><pre>{JSON.stringify(evidence.content, null, 2)}</pre></> : <small>Loading authorized evidence…</small>}</article>)}</div>}
          {canRespond ? <form onSubmit={(event) => void sendChat(event)}><label>Question<input aria-label="Ask about this investigation" value={chatInput} onChange={(event) => setChatInput(event.target.value)} maxLength={4000} placeholder="What evidence supports the finding?" /></label><button type="submit" disabled={chatBusy || !chatInput.trim()}>Send</button>{chatTurn.current && <button type="button" onClick={reconnectChat}>Reconnect chat</button>}</form> : <p role="status">Viewers can inspect persisted findings and citations but cannot create chat turns.</p>}
        </>}
      </section>}
    </main>
  );
}

function FindingView({ finding, onCite }: { finding: Finding; onCite: (id: string) => void }) {
  const insufficient = finding.status === "inconclusive" || finding.hypotheses.some((hypothesis) => hypothesis.state === "insufficient_evidence");
  return <section className="finding-panel" aria-labelledby="finding-heading">
    <div className="section-heading"><div><p className="eyebrow">STRUCTURED FINDING · {finding.schema_version ?? "finding"}</p><h3 id="finding-heading">Finding</h3></div><span className={`finding-status finding-${finding.status}`}>{finding.status}</span></div>
    {insufficient && <p className="uncertainty" role="status"><strong>Insufficient evidence to confirm a root cause.</strong> Treat hypotheses as unresolved and recommendations as advisory.</p>}
    <p className="finding-summary">{finding.summary}</p>
    <section aria-labelledby="facts-heading"><h4 id="facts-heading">Observed facts</h4>{finding.observed_facts.length ? <ul className="finding-list">{finding.observed_facts.map((fact, index) => <li key={`${fact.statement}-${index}`}><div>{fact.statement}</div><EvidenceLinks ids={fact.evidence_ids} onCite={onCite} /></li>)}</ul> : <p>No confirmed observations were recorded.</p>}</section>
    <section aria-labelledby="hypotheses-heading"><h4 id="hypotheses-heading">Hypotheses and uncertainty</h4>{finding.hypotheses.length ? <ul className="finding-list">{finding.hypotheses.map((hypothesis) => <li key={hypothesis.id}><strong>{hypothesis.statement}</strong><span>{hypothesis.state} · {hypothesis.confidence} confidence</span>{hypothesis.supporting_evidence_ids.length > 0 && <EvidenceLinks ids={hypothesis.supporting_evidence_ids} onCite={onCite} label="Supporting evidence" />}{hypothesis.contradicting_evidence_ids.length > 0 && <EvidenceLinks ids={hypothesis.contradicting_evidence_ids} onCite={onCite} label="Contradicting evidence" />}</li>)}</ul> : <p>No hypotheses were recorded.</p>}{finding.unknowns.length ? <><h5>Unknowns</h5><ul>{finding.unknowns.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul></> : <p>No additional unknowns recorded.</p>}</section>
    <section aria-labelledby="recommendations-heading"><h4 id="recommendations-heading">Recommended actions</h4>{finding.recommended_actions.length ? <ul className="finding-list">{finding.recommended_actions.map((recommendation, index) => <li key={`${recommendation.action}-${index}`}><span className="advisory">Advisory</span><p>{recommendation.action}</p><EvidenceLinks ids={recommendation.rationale_evidence_ids} onCite={onCite} label="Rationale" /></li>)}</ul> : <p>No recommended actions were recorded.</p>}</section>
    <section aria-labelledby="evidence-heading"><h4 id="evidence-heading">Supporting evidence and provenance</h4>{finding.evidence.length ? <div className="finding-evidence">{finding.evidence.map((item) => <article key={item.id} id={`finding-evidence-${item.id}`} className="evidence-card"><h5>{item.tool}</h5><dl><div><dt>Evidence ID</dt><dd>{item.id}</dd></div><div><dt>Captured</dt><dd><time dateTime={item.captured_at}>{new Date(item.captured_at).toLocaleString()}</time></dd></div><div><dt>Provenance</dt><dd>{item.provenance}</dd></div></dl><details><summary>View evidence data</summary><pre>{JSON.stringify(item.content, null, 2)}</pre></details></article>)}</div> : <p>No supporting evidence was persisted.</p>}</section>
  </section>;
}

function EvidenceLinks({ ids, onCite, label = "Citations" }: { ids: string[]; onCite: (id: string) => void; label?: string }) {
  if (!ids.length) return <span className="muted">No evidence cited</span>;
  return <div className="evidence-links"><span>{label}:</span>{ids.map((id) => <button type="button" className="text-link" data-evidence-id={id} key={id} onClick={() => onCite(id)}>Evidence {id.slice(0, 8)}</button>)}</div>;
}

createRoot(document.getElementById("root")!).render(<App />);
