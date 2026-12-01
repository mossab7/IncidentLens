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
type Investigation = { id: string; incident_id: string; status: string };
type ChatMessage = { id: string; role: "user" | "assistant"; text: string; status?: string; evidenceIds?: string[] };
type ChatEvidence = { id: string; tool: string; provenance: string; captured_at: string; content: Record<string, unknown> };
const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const headers = { Authorization: "Bearer dev-owner-token", "Content-Type": "application/json" };
async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, { ...init, headers: { ...headers, ...init?.headers } });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}
function App() {
  const [incidents, setIncidents] = useState<Incident[]>([]); const [title, setTitle] = useState(""); const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(true); const [refreshing, setRefreshing] = useState(false); const [selectedIncident, setSelectedIncident] = useState<Incident | null>(null); const [detailLoading, setDetailLoading] = useState(false); const [detailError, setDetailError] = useState<string | null>(null); const [search, setSearch] = useState(""); const [statusFilter, setStatusFilter] = useState("all"); const [severityFilter, setSeverityFilter] = useState("all"); const [investigation, setInvestigation] = useState<Investigation | null>(null); const [events, setEvents] = useState<string[]>([]); const [chat, setChat] = useState<ChatMessage[]>([]); const [citationEvidence, setCitationEvidence] = useState<Record<string, ChatEvidence | null>>({}); const [chatInput, setChatInput] = useState(""); const [chatBusy, setChatBusy] = useState(false); const [grafana, setGrafana] = useState<Record<string, GrafanaDashboard[] | null>>({}); const [grafanaBusy, setGrafanaBusy] = useState<string | null>(null); const stream = useRef<AbortController | null>(null); const chatStream = useRef<AbortController | null>(null); const lastEventId = useRef(0); const lastChatEventId = useRef(0); const chatTurn = useRef<string | null>(null);
  const refresh = async () => {
    setRefreshing(true);
    try {
      const rows = await api<Incident[]>("/api/v1/incidents?limit=100");
      setIncidents(rows);
      setError(null);
      if (selectedIncident) {
        const current = rows.find((incident) => incident.id === selectedIncident.id);
        if (current) setSelectedIncident(current);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load incidents");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };
  useEffect(() => { void refresh(); }, []);
  const visibleIncidents = incidents.filter((incident) => {
    const matchesSearch = incident.title.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase());
    return matchesSearch && (statusFilter === "all" || incident.status === statusFilter) && (severityFilter === "all" || incident.severity === severityFilter);
  });
  async function openIncident(incident: Incident) {
    setSelectedIncident(incident); setDetailLoading(true); setDetailError(null);
    try { setSelectedIncident(await api<Incident>(`/api/v1/incidents/${incident.id}`)); }
    catch (err) { setDetailError(err instanceof Error ? err.message : "Unable to load incident details"); }
    finally { setDetailLoading(false); }
  }
  async function submit(event: FormEvent) { event.preventDefault(); if (!title.trim()) return; try { await api<Incident>("/api/v1/incidents", { method: "POST", body: JSON.stringify({ title: title.trim(), severity: "warning" }) }); setTitle(""); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Unable to create incident"); } }
  async function connectEvents(item: Investigation) { stream.current?.abort(); const controller = new AbortController(); stream.current = controller; const response = await fetch(`${baseUrl}/api/v1/investigations/${item.id}/events`, { headers: { Authorization: headers.Authorization, "Last-Event-ID": String(lastEventId.current) }, signal: controller.signal }); if (!response.ok || !response.body) throw new Error(`Event stream failed (${response.status})`); const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = ""; while (!controller.signal.aborted) { const next = await reader.read(); if (next.done) break; buffer += decoder.decode(next.value, { stream: true }); const frames = buffer.split("\n\n"); buffer = frames.pop() ?? ""; for (const frame of frames) { const id = frame.match(/^id: (\d+)$/m)?.[1]; const data = frame.match(/^data: (.*)$/m)?.[1]; const kind = frame.match(/^event: (.*)$/m)?.[1]; if (id && data && kind) { lastEventId.current = Number(id); setEvents((current) => [...current, `${kind}: ${data}`]); } } } }
  async function investigate(incident: Incident) { try { const item = await api<Investigation>(`/api/v1/incidents/${incident.id}/investigations`, { method: "POST" }); chatStream.current?.abort(); setInvestigation(item); setEvents([]); setChat([]); setCitationEvidence({}); chatTurn.current = null; lastChatEventId.current = 0; lastEventId.current = 0; void connectEvents(item).catch((err: Error) => { if (err.name !== "AbortError") setError(err.message); }); } catch (err) { setError(err instanceof Error ? err.message : "Unable to start investigation"); } }
  async function connectChat(item: Investigation, turnId: string) {
    chatStream.current?.abort(); const controller = new AbortController(); chatStream.current = controller;
    const headers = { Authorization: "Bearer dev-owner-token", ...(lastChatEventId.current ? { "Last-Event-ID": String(lastChatEventId.current) } : {}) };
    const response = await fetch(`${baseUrl}/api/v1/investigations/${item.id}/chat/turns/${turnId}/events`, { headers, signal: controller.signal });
    if (!response.ok || !response.body) throw new Error(`Chat stream failed (${response.status})`);
    const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
    while (!controller.signal.aborted) {
      const next = await reader.read(); if (next.done) break; buffer += decoder.decode(next.value, { stream: true });
      const frames = buffer.split("\n\n"); buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const id = frame.match(/^id: (\d+)$/m)?.[1]; const data = frame.match(/^data: (.*)$/m)?.[1]; const kind = frame.match(/^event: (.*)$/m)?.[1];
        if (!id || !data || !kind || Number(id) <= lastChatEventId.current) continue;
        lastChatEventId.current = Number(id); const payload = JSON.parse(data) as { text?: string; code?: string; evidence_ids?: string[] };
        if (kind === "completed" && payload.evidence_ids?.length) {
          const ids = payload.evidence_ids;
          setCitationEvidence((current) => ({ ...current, ...Object.fromEntries(ids.map((evidenceId) => [evidenceId, current[evidenceId] ?? null])) }));
          void Promise.all(ids.map(async (evidenceId) => {
            try { return [evidenceId, await api<ChatEvidence>(`/api/v1/investigations/${item.id}/chat/evidence/${evidenceId}`)] as const; }
            catch { return [evidenceId, null] as const; }
          })).then((rows) => setCitationEvidence((current) => ({ ...current, ...Object.fromEntries(rows) })));
        }
        setChat((current) => current.map((message) => message.id !== turnId ? message : kind === "delta" ? { ...message, text: message.text + (payload.text ?? ""), status: "streaming" } : kind === "completed" ? { ...message, text: payload.text ?? message.text, evidenceIds: payload.evidence_ids ?? [], status: "completed" } : kind === "failed" ? { ...message, text: "", status: `failed: ${payload.code ?? "generation_failed"}` } : message));
        if (kind === "completed" || kind === "failed") { setChatBusy(false); return; }
      }
    }
    setChatBusy(false);
  }
  async function sendChat(event: FormEvent) {
    event.preventDefault(); if (!investigation || !chatInput.trim() || chatBusy) return;
    const message = chatInput; const clientTurnId = typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`; setChatInput(""); setChatBusy(true); setChat((current) => [...current, { id: `user-${clientTurnId}`, role: "user", text: message }, { id: clientTurnId, role: "assistant", text: "", status: "queued" }]);
    try {
      const accepted = await api<{ id: string }>(`/api/v1/investigations/${investigation.id}/chat/turns`, { method: "POST", body: JSON.stringify({ client_turn_id: clientTurnId, message }) });
      chatTurn.current = accepted.id; lastChatEventId.current = 0; setChat((current) => current.map((item) => item.id === clientTurnId ? { ...item, id: accepted.id } : item)); await connectChat(investigation, accepted.id);
    } catch (err) { if (err instanceof Error && err.name === "AbortError") return; setChatBusy(false); setChat((current) => current.map((item) => item.id === clientTurnId ? { ...item, status: "Unable to connect. Use Reconnect to resume." } : item)); }
  }
  function reconnectChat() { if (investigation && chatTurn.current) { setChatBusy(true); void connectChat(investigation, chatTurn.current).catch(() => setChatBusy(false)); } }
  async function resolve(incident: Incident) { try { const updated = await api<Incident>(`/api/v1/incidents/${incident.id}/resolve`, { method: "POST" }); setSelectedIncident(updated); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Unable to resolve incident"); } }
  async function findGrafana(incident: Incident) { setGrafanaBusy(incident.id); try { const response = await api<{ dashboards: GrafanaDashboard[] }>(`/api/v1/incidents/${incident.id}/grafana/dashboards?q=${encodeURIComponent(incident.title)}`); setGrafana((current) => ({ ...current, [incident.id]: response.dashboards })); } catch { setGrafana((current) => ({ ...current, [incident.id]: [] })); } finally { setGrafanaBusy(null); } }
  function reconnect() { if (investigation) void connectEvents(investigation).catch((err: Error) => { if (err.name !== "AbortError") setError(err.message); }); }
  return <main><header><p className="eyebrow">INCIDENTLENS · LOCAL DEMO MODE</p><h1>Incident operations</h1><p>Evidence-backed investigations. Demo telemetry is clearly labeled.</p></header><section aria-labelledby="incidents-heading"><div className="section-heading"><div><h2 id="incidents-heading">Incidents</h2><p className="muted">Showing up to 100 most recent incidents in this workspace.</p></div><button type="button" onClick={() => void refresh()} disabled={refreshing}>{refreshing ? "Refreshing…" : "Refresh incidents"}</button></div><form className="create-form" onSubmit={submit}><label htmlFor="new-incident">New incident<input id="new-incident" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Describe the incident" /></label><button type="submit" disabled={!title.trim()}>Create</button></form>{error && <p role="alert" className="error">{error} <button onClick={() => void refresh()}>Retry</button></p>}{loading ? <p role="status" aria-busy="true">Loading incidents…</p> : error && incidents.length === 0 ? null : incidents.length === 0 ? <p role="status" className="empty">No incidents yet.</p> : <><div className="filters" aria-label="Incident filters"><label htmlFor="incident-search">Search incidents<input id="incident-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search by title" /></label><div className="filter-field"><label htmlFor="status-filter">Status</label><select id="status-filter" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option><option value="open">Open</option><option value="resolved">Resolved</option></select></div><div className="filter-field"><label htmlFor="severity-filter">Severity</label><select id="severity-filter" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}><option value="all">All severities</option><option value="info">Info</option><option value="warning">Warning</option><option value="critical">Critical</option></select></div><button type="button" className="secondary" onClick={() => { setSearch(""); setStatusFilter("all"); setSeverityFilter("all"); }}>Clear filters</button></div>{visibleIncidents.length === 0 ? <p role="status" className="empty">No incidents match these filters.</p> : <ul className="incident-list">{visibleIncidents.map((incident) => <li key={incident.id} className="incident-row"><div className="incident-summary"><strong>{incident.title}</strong><span>{incident.severity} · {incident.status}</span>{grafana[incident.id] && <div aria-label="Grafana dashboards">{grafana[incident.id]?.map((dashboard) => <a key={dashboard.uid} href={dashboard.href} target="_blank" rel="noreferrer">{dashboard.title}</a>)}</div>}</div><div className="actions"><button className="secondary" onClick={() => void openIncident(incident)}>Details</button><button onClick={() => void findGrafana(incident)} disabled={grafanaBusy === incident.id}>{grafanaBusy === incident.id ? "Searching…" : "Grafana dashboards"}</button><button onClick={() => void investigate(incident)}>Investigate</button>{incident.status !== "resolved" && <button className="danger" onClick={() => void resolve(incident)}>Resolve</button>}</div></li>)}</ul>}</>}{detailLoading && <p role="status" aria-busy="true">Loading incident details…</p>}{detailError && <p role="alert" className="error">{detailError} <button onClick={() => selectedIncident && void openIncident(selectedIncident)}>Retry details</button></p>}{selectedIncident && !detailLoading && !detailError && <aside className="incident-detail" aria-label="Incident details" aria-labelledby="incident-detail-heading"><div className="section-heading"><div><p className="eyebrow">INCIDENT DETAIL</p><h3 id="incident-detail-heading">{selectedIncident.title}</h3></div><button type="button" className="secondary" onClick={() => setSelectedIncident(null)}>Close details</button></div><dl><div><dt>Status</dt><dd>{selectedIncident.status}</dd></div><div><dt>Severity</dt><dd>{selectedIncident.severity}</dd></div><div><dt>Created</dt><dd><time dateTime={selectedIncident.created_at}>{new Date(selectedIncident.created_at).toLocaleString()}</time></dd></div><div><dt>Labels</dt><dd>{Object.keys(selectedIncident.labels).length ? Object.entries(selectedIncident.labels).map(([key, value]) => <span key={key} className="label-chip">{key}: {value}</span>) : "No labels"}</dd></div></dl>{selectedIncident.status !== "resolved" && <button className="danger" onClick={() => void resolve(selectedIncident)}>Resolve incident</button>}</aside>}</section>{investigation && <section aria-live="polite"><h2>Investigation</h2><p>Investigation status: {investigation.status}</p><button onClick={reconnect}>Reconnect event stream</button><ul aria-label="Investigation events">{events.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul><h3>Chat</h3><div className="chat" aria-live="polite">{chat.map((item) => <article key={item.id} data-role={item.role}><strong>{item.role === "user" ? "You" : "IncidentLens"}</strong><p>{item.text}</p>{item.status && item.status !== "completed" && <small>{item.status}</small>}{item.evidenceIds?.map((id) => <a key={id} href={`#evidence-${id}`}>Evidence {id.slice(0, 8)}</a>)}</article>)}</div>{Object.keys(citationEvidence).length > 0 && <div aria-label="Evidence details" className="chat">{Object.entries(citationEvidence).map(([id, evidence]) => <article key={id} id={`evidence-${id}`}><strong>Evidence {id.slice(0, 8)}</strong>{evidence ? <><p>{evidence.tool} · {evidence.provenance}</p><pre>{JSON.stringify(evidence.content, null, 2)}</pre></> : <small>Loading authorized evidence…</small>}</article>)}</div>}<form onSubmit={(event) => void sendChat(event)}><label>Question<input aria-label="Ask about this investigation" value={chatInput} onChange={(event) => setChatInput(event.target.value)} maxLength={4000} placeholder="What evidence supports the finding?" /></label><button type="submit" disabled={chatBusy || !chatInput.trim()}>Send</button>{chatTurn.current && <button type="button" onClick={reconnectChat}>Reconnect chat</button>}</form></section>}</main>;
}
createRoot(document.getElementById("root")!).render(<App />);
