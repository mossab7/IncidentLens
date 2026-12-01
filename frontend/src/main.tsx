import { FormEvent, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

type Incident = { id: string; title: string; status: string; severity: string };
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
  const [incidents, setIncidents] = useState<Incident[]>([]); const [title, setTitle] = useState(""); const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(true); const [investigation, setInvestigation] = useState<Investigation | null>(null); const [events, setEvents] = useState<string[]>([]); const [chat, setChat] = useState<ChatMessage[]>([]); const [citationEvidence, setCitationEvidence] = useState<Record<string, ChatEvidence | null>>({}); const [chatInput, setChatInput] = useState(""); const [chatBusy, setChatBusy] = useState(false); const [grafana, setGrafana] = useState<Record<string, GrafanaDashboard[] | null>>({}); const [grafanaBusy, setGrafanaBusy] = useState<string | null>(null); const stream = useRef<AbortController | null>(null); const chatStream = useRef<AbortController | null>(null); const lastEventId = useRef(0); const lastChatEventId = useRef(0); const chatTurn = useRef<string | null>(null);
  const refresh = () => api<Incident[]>("/api/v1/incidents").then(setIncidents).catch((err: Error) => setError(err.message)).finally(() => setLoading(false));
  useEffect(() => { void refresh(); }, []);
  async function submit(event: FormEvent) { event.preventDefault(); if (!title.trim()) return; try { await api<Incident>("/api/v1/incidents", { method: "POST", body: JSON.stringify({ title, severity: "warning" }) }); setTitle(""); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Unable to create incident"); } }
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
  async function resolve(incident: Incident) { try { await api<Incident>(`/api/v1/incidents/${incident.id}/resolve`, { method: "POST" }); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Unable to resolve incident"); } }
  async function findGrafana(incident: Incident) { setGrafanaBusy(incident.id); try { const response = await api<{ dashboards: GrafanaDashboard[] }>(`/api/v1/incidents/${incident.id}/grafana/dashboards?q=${encodeURIComponent(incident.title)}`); setGrafana((current) => ({ ...current, [incident.id]: response.dashboards })); } catch { setGrafana((current) => ({ ...current, [incident.id]: [] })); } finally { setGrafanaBusy(null); } }
  function reconnect() { if (investigation) void connectEvents(investigation).catch((err: Error) => { if (err.name !== "AbortError") setError(err.message); }); }
  return <main><header><p className="eyebrow">INCIDENTLENS · DEMO MODE</p><h1>Incident operations</h1><p>Evidence-backed investigations. Demo telemetry is clearly labeled.</p></header><section><h2>Open incidents</h2><form onSubmit={submit}><label>New incident<input aria-label="New incident" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Describe the incident" /></label><button type="submit">Create</button></form>{error && <p role="alert" className="error">{error} <button onClick={refresh}>Retry</button></p>}{loading ? <p aria-busy="true">Loading incidents…</p> : incidents.length === 0 ? <p>No incidents yet.</p> : <ul>{incidents.map((incident) => <li key={incident.id}><div><strong>{incident.title}</strong><span>{incident.severity} · {incident.status}</span>{grafana[incident.id] && <div aria-label="Grafana dashboards">{grafana[incident.id]?.map((dashboard) => <a key={dashboard.uid} href={dashboard.href} target="_blank" rel="noreferrer">{dashboard.title}</a>)}</div>}</div><div className="actions"><button onClick={() => void findGrafana(incident)} disabled={grafanaBusy === incident.id}>{grafanaBusy === incident.id ? "Searching…" : "Grafana dashboards"}</button><button onClick={() => void investigate(incident)}>Investigate</button>{incident.status !== "resolved" && <button onClick={() => void resolve(incident)}>Resolve</button>}</div></li>)}</ul>}</section>{investigation && <section aria-live="polite"><h2>Investigation</h2><p>Investigation status: {investigation.status}</p><button onClick={reconnect}>Reconnect event stream</button><ul aria-label="Investigation events">{events.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul><h3>Chat</h3><div className="chat" aria-live="polite">{chat.map((item) => <article key={item.id} data-role={item.role}><strong>{item.role === "user" ? "You" : "IncidentLens"}</strong><p>{item.text}</p>{item.status && item.status !== "completed" && <small>{item.status}</small>}{item.evidenceIds?.map((id) => <a key={id} href={`#evidence-${id}`}>Evidence {id.slice(0, 8)}</a>)}</article>)}</div>{Object.keys(citationEvidence).length > 0 && <div aria-label="Evidence details" className="chat">{Object.entries(citationEvidence).map(([id, evidence]) => <article key={id} id={`evidence-${id}`}><strong>Evidence {id.slice(0, 8)}</strong>{evidence ? <><p>{evidence.tool} · {evidence.provenance}</p><pre>{JSON.stringify(evidence.content, null, 2)}</pre></> : <small>Loading authorized evidence…</small>}</article>)}</div>}<form onSubmit={(event) => void sendChat(event)}><label>Question<input aria-label="Ask about this investigation" value={chatInput} onChange={(event) => setChatInput(event.target.value)} maxLength={4000} placeholder="What evidence supports the finding?" /></label><button type="submit" disabled={chatBusy || !chatInput.trim()}>Send</button>{chatTurn.current && <button type="button" onClick={reconnectChat}>Reconnect chat</button>}</form></section>}</main>;
}
createRoot(document.getElementById("root")!).render(<App />);
