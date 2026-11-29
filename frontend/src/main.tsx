import { FormEvent, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

type Incident = { id: string; title: string; status: string; severity: string };
const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const headers = { Authorization: "Bearer dev-owner-token", "Content-Type": "application/json" };
async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, { ...init, headers: { ...headers, ...init?.headers } });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}
function App() {
  const [incidents, setIncidents] = useState<Incident[]>([]); const [title, setTitle] = useState(""); const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(true);
  const refresh = () => api<Incident[]>("/api/v1/incidents").then(setIncidents).catch((err: Error) => setError(err.message)).finally(() => setLoading(false));
  useEffect(() => { void refresh(); }, []);
  async function submit(event: FormEvent) { event.preventDefault(); if (!title.trim()) return; try { await api<Incident>("/api/v1/incidents", { method: "POST", body: JSON.stringify({ title, severity: "warning" }) }); setTitle(""); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Unable to create incident"); } }
  return <main><header><p className="eyebrow">INCIDENTLENS · DEMO MODE</p><h1>Incident operations</h1><p>Evidence-backed investigations. Demo telemetry is clearly labeled.</p></header><section><h2>Open incidents</h2><form onSubmit={submit}><label>New incident<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Describe the incident" /></label><button type="submit">Create</button></form>{error && <p role="alert" className="error">{error} <button onClick={refresh}>Retry</button></p>}{loading ? <p aria-busy="true">Loading incidents…</p> : incidents.length === 0 ? <p>No incidents yet.</p> : <ul>{incidents.map((incident) => <li key={incident.id}><strong>{incident.title}</strong><span>{incident.severity} · {incident.status}</span></li>)}</ul>}</section></main>;
}
createRoot(document.getElementById("root")!).render(<App />);
