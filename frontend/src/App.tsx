import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MapView, { type HospitalMarker, type LatLon, type SignalMarker } from "./MapView";

type ResQEvent = { id: string; type: string; ts: string; trip_id: string | null; payload: Record<string, unknown> };
type Hospital = HospitalMarker & { name?: string; available_beds?: number; total_beds?: number; facilities?: string[]; trauma_level?: number; accepting?: boolean };
type Signal = SignalMarker & { road?: string; seconds_to_change?: number; priority_capable?: boolean };
type ScoredHospital = { id: string; name: string; score: number; eta_minutes: number | null; available_beds: number; facilities: string[]; breakdown: Record<string, number> };
type HospitalLike = { name?: string; trauma_level?: number | null; total_beds?: number; available_beds?: number; facilities?: string[]; accepting?: boolean };
type Trip = { id: string; state: string; destination_hospital_id: string | null; eta: string | null; current_route: GeoJSON.Feature | null; recommendations?: ScoredHospital[] };

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";
const WS_URL = import.meta.env.VITE_WS_URL ?? "ws://localhost:8000/api/v1/ws";
const DEFAULT_LOCATION: LatLon = { lat: 12.9100, lon: 77.5200 };
const AMBULANCE_ID = "AMB-01";
const FACILITY_OPTIONS = ["EMERGENCY", "ICU", "TRAUMA", "CATH_LAB", "STROKE", "BURN", "NICU", "SURGERY"];
const MAP_LEGEND = [["🚑", "Start"], ["●", "Route"], ["🏥", "Hospital"], ["■", "Traffic"], ["▣", "Green-wave"]];

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}
function json(body: unknown): RequestInit { return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }; }
function num(v: unknown, digits = 1): string { return typeof v === "number" ? v.toFixed(digits) : "—"; }
function str(v: unknown): string { return v == null || v === "" ? "—" : String(v); }
function formatDistance(m: number | null): string { if (m == null) return "—"; const value = m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`; return `~${value}`; }
function formatSeconds(s: number | null): string { if (s == null) return "—"; return s >= 60 ? `${Math.round(s / 60)} min` : `${Math.round(s)} s`; }
function formatTime(ts: unknown): string { if (!ts) return "—"; const d = new Date(String(ts)); return Number.isNaN(d.getTime()) ? "—" : d.toLocaleTimeString(); }

export default function App() {
  const [events, setEvents] = useState<ResQEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [ambulance, setAmbulance] = useState<LatLon | null>(DEFAULT_LOCATION);
  const [selectedLocation, setSelectedLocation] = useState<LatLon>(DEFAULT_LOCATION);
  const [eta, setEta] = useState<Record<string, unknown> | null>(null);
  const [greenWave, setGreenWave] = useState<Record<string, unknown> | null>(null);
  const [route, setRoute] = useState<GeoJSON.Feature | null>(null);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [recommendations, setRecommendations] = useState<ScoredHospital[]>([]);
  const [upcoming, setUpcoming] = useState<SignalMarker[]>([]);
  const [requiredFacilities, setRequiredFacilities] = useState<string[]>(["EMERGENCY"]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const tripId = trip?.id ?? null;
  const tripIdRef = useRef<string | null>(null);
  const destination = recommendations[0] ?? null;
  const routeMeta = route as (GeoJSON.Feature & { distance_m?: number; duration_s?: number }) | null;
  const routeDistance = typeof routeMeta?.properties?.distance_m === "number" ? routeMeta.properties.distance_m : typeof routeMeta?.distance_m === "number" ? routeMeta.distance_m : routeLengthM(route);
  const routeDuration = typeof routeMeta?.properties?.duration_s === "number" ? routeMeta.properties.duration_s : typeof routeMeta?.duration_s === "number" ? routeMeta.duration_s : null;
  const greenWaveActive = (greenWave as { active?: boolean } | null)?.active ?? false;
  const suggestedSpeed = (greenWave as { suggested_speed_mps?: number } | null)?.suggested_speed_mps ?? null;

  async function loadStatic() {
    const [h, s] = await Promise.all([api<Hospital[]>("/api/v1/hospitals"), api<Signal[]>("/api/v1/signals")]);
    setHospitals(h); setSignals(s);
  }

  async function loadTripDetails(id: string) {
    const [t, r, e, sig, ev] = await Promise.all([
      api<Trip>(`/api/v1/trips/${id}`),
      api<GeoJSON.Feature>(`/api/v1/trips/${id}/route`),
      api<Record<string, unknown>>(`/api/v1/trips/${id}/eta`),
      api<{ upcoming: SignalMarker[]; green_wave: Record<string, unknown> }>(`/api/v1/trips/${id}/signals`),
      api<ResQEvent[]>(`/api/v1/events?trip_id=${id}&limit=50`).catch(() => []),
    ]);
    setTrip(t); setRoute(r); setEta(e); setUpcoming(sig.upcoming); setGreenWave(sig.green_wave); setEvents(ev);
  }

  async function startDemo(loc: LatLon) {
    const id = ++requestId.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true); setError(null); setSelectedLocation(loc); setAmbulance(loc);
    try {
      const created = await api<Trip>("/api/v1/trips", { ...json({ ambulance_id: AMBULANCE_ID, lat: loc.lat, lon: loc.lon, required_facilities: requiredFacilities, patient_case: { source: "small-scale-demo" } }), signal: controller.signal });
      if (id !== requestId.current) return;
      setTrip(created); setRoute(created.current_route); setEta({ eta: created.eta }); setRecommendations(created.recommendations ?? []);

      const [sig, ev] = await Promise.all([
        api<{ upcoming: SignalMarker[]; green_wave: Record<string, unknown> }>(`/api/v1/trips/${created.id}/signals`, { signal: controller.signal }),
        api<ResQEvent[]>(`/api/v1/events?trip_id=${created.id}&limit=50`, { signal: controller.signal }).catch(() => []),
      ]);
      if (id !== requestId.current) return;
      setUpcoming(sig.upcoming); setGreenWave(sig.green_wave); setEvents(ev);
    } catch (e) { if (id === requestId.current && !(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof Error ? e.message : String(e)); } finally { if (id === requestId.current) { setLoading(false); abortRef.current = null; } }
  }

  async function refresh(id = tripId) { if (!id) return; setLoading(true); try { await loadTripDetails(id); } catch (e) { setError(String(e)); } finally { setLoading(false); } }
  async function action(path: string) { if (!tripId) return; setLoading(true); setError(null); try { await api(`/api/v1/trips/${tripId}/${path}`, json({})); await loadTripDetails(tripId); } catch (e) { setError(String(e)); } finally { setLoading(false); } }
  function toggleFacility(f: string) { setRequiredFacilities((prev) => prev.includes(f) ? prev.filter((x) => x !== f) : [...prev, f]); }
  function useMyLocation() { if (!navigator.geolocation) { setError("Geolocation not available; using RR Nagar demo location."); void startDemo(DEFAULT_LOCATION); return; } navigator.geolocation.getCurrentPosition((p) => void startDemo({ lat: p.coords.latitude, lon: p.coords.longitude }), () => void startDemo(DEFAULT_LOCATION), { enableHighAccuracy: true, timeout: 8000 }); }

  useEffect(() => { tripIdRef.current = tripId; }, [tripId]);
  useEffect(() => { void loadStatic(); void startDemo(DEFAULT_LOCATION); }, []);
  useEffect(() => {
    const ws = new WebSocket(WS_URL);
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onmessage = (msg) => {
      const evt = JSON.parse(msg.data) as ResQEvent;
      setEvents((p) => [evt, ...p].slice(0, 80));
      if (evt.type === "ETA_UPDATED") { setEta(evt.payload); }
      if (evt.type === "GREEN_WAVE_UPDATE") { setGreenWave(evt.payload); }
      if (evt.type === "ROUTE_UPDATED" || evt.type === "HOSPITAL_CHANGED") {
        const id = evt.trip_id ?? tripIdRef.current;
        if (id) void loadTripDetails(id).catch(() => {});
      }
      if (evt.type === "HOSPITAL_CHANGED" || evt.type === "SIGNAL_UPDATE") void loadStatic().catch(() => {});
    };
    return () => ws.close();
  }, []);

  const signalMarkers = useMemo<SignalMarker[]>(() => signals.map((s) => ({ ...s, greenWave: greenWaveIds(greenWave).includes(s.id) })), [signals, greenWave]);
  const hospitalLatLon = useMemo(() => routeEnd(route), [route]);
  const handleMapClick = useCallback((loc: LatLon) => void startDemo(loc), [requiredFacilities]);
  const destinationId = trip?.destination_hospital_id ?? null;
  const destinationRec = destinationId ? recommendations.find((h) => h.id === destinationId) : undefined;
  const destinationHospital = destinationId ? hospitals.find((h) => h.id === destinationId) : undefined;
  const picked = destinationRec || destinationHospital ? { ...(destinationHospital ?? {}), ...(destinationRec ?? {}) } : destination ?? null;
  const trafficList = (upcoming.length ? upcoming : signalMarkers).slice(0, 6);

  return <div className="app">
    <header className="topbar">
      <div className="brand"><div className="brandMark">🚑</div><div><h1>ResQWave</h1><p>RR Nagar ambulance dispatch demo</p></div></div>
      <div className="headerActions"><span className="badge">Small-scale demo</span><span className={`status ${connected ? "on" : "off"}`}><i />{connected ? "Live" : "Offline"} · {events.length} events</span></div>
    </header>

    <section className="hero">
      <div className="heroText"><span className="eyebrow">Next stop</span><h2>{loading ? "Finding best hospital…" : picked?.name ?? "Finding nearest suitable hospital…"}</h2><p>Click the map or use your location. We show nearest suitable hospital, route, ETA, traffic, green-wave, reassessment, and events.</p></div>
      <div className="actions"><button type="button" className="primary" onClick={() => void startDemo(DEFAULT_LOCATION)}>RR Nagar demo</button><button type="button" onClick={useMyLocation}>Use my location</button><button type="button" disabled={!tripId} onClick={() => void action("recalculate")}>Recalculate</button><button type="button" disabled={!tripId} onClick={() => void action("reassess")}>Reassess hospital</button><button type="button" disabled={!tripId} onClick={() => void refresh()}>Refresh</button></div>
    </section>

    <section className="summaryGrid" aria-label="trip summary"><Metric title="Next hospital" value={picked?.name ?? "—"} hint={picked && "score" in picked && typeof picked.score === "number" ? `score ${picked.score.toFixed(3)}` : "waiting"} /><Metric title="ETA" value={formatTime(trip?.eta ?? eta?.eta)} hint={formatSeconds(typeof eta?.remaining_seconds === "number" ? eta.remaining_seconds : routeDuration)} /><Metric title="Distance" value={formatDistance(routeDistance)} hint={routeDuration ? `${formatSeconds(routeDuration)} route` : "route"} /><Metric title="Traffic" value={greenWaveActive ? "Green-wave" : `${trafficList.length} signals`} hint={suggestedSpeed ? `${suggestedSpeed.toFixed(1)} m/s suggested` : "simulated"} /></section>

    <section className="facilities" aria-label="required facilities"><span className="label">Required facilities</span>{FACILITY_OPTIONS.map((f) => <button type="button" key={f} className={requiredFacilities.includes(f) ? "chip on" : "chip"} aria-pressed={requiredFacilities.includes(f)} onClick={() => toggleFacility(f)}>{f}</button>)}</section>
    {error && <div className="error" role="alert"><b>Could not update</b><span>{error}</span></div>}

    <main className="grid">
      <section className="card mapcard"><div className="cardHead"><div><h2>Live map</h2><p>Click anywhere to choose start · small-scale demo</p></div><span className="pill">RR Nagar</span></div><MapView ambulance={ambulance ?? selectedLocation} route={route} hospital={hospitalLatLon} hospitals={hospitals} signals={signalMarkers} onSelectLocation={handleMapClick} /><div className="legend">{MAP_LEGEND.map(([icon, label]) => <span key={label}><b>{icon}</b>{label}</span>)}<em>selected {num(selectedLocation.lat, 4)}, {num(selectedLocation.lon, 4)}</em></div></section>
      <aside className="side"><section className="card hospitalCard"><h2>Nearest suitable hospital</h2><HospitalDetail h={picked} /></section><section className="card"><h2>Route + ETA</h2><KV k="State" v={trip?.state} /><KV k="ETA" v={formatTime(trip?.eta ?? eta?.eta)} /><KV k="Remaining" v={formatSeconds(typeof eta?.remaining_seconds === "number" ? eta.remaining_seconds : routeDuration)} /><KV k="Distance" v={formatDistance(routeDistance)} /><KV k="Confidence" v={eta && typeof eta.confidence === "number" ? `${num(eta.confidence, 2)}` : "~approx"} /><KV k="Destination" v={trip?.destination_hospital_id} /></section><section className="card"><h2>Traffic + green-wave</h2><KV k="Upcoming" v={`${trafficList.length}`} /><KV k="Green-wave" v={greenWaveActive ? "active" : "inactive"} /><KV k="Suggested speed" v={suggestedSpeed ? `${suggestedSpeed.toFixed(1)} m/s` : "~approx speed"} /><div className="trafficList">{trafficList.map((s) => <div key={s.id}><span className={`signalDot ${(s.phase_state ?? s.current_phase ?? "RED").toLowerCase()}`} /><b>{s.id}</b><span>{s.phase_state ?? s.current_phase ?? "RED"}</span><small>{s.road ?? ""}</small></div>)}</div></section></aside>
    </main>

    <section className="card recommendations"><div className="cardHead"><div><h2>Hospital recommendation</h2><p>Hard filters + travel time + beds + facilities + freshness</p></div></div><div className="recgrid">{recommendations.length ? recommendations.map((h) => <article className="rec" key={h.id}><b>{h.name}</b><span>score {(h.score ?? 0).toFixed(3)} · ETA {h.eta_minutes ?? "—"} min · beds {h.available_beds}</span><div className="miniBars"><i style={{ width: `${Math.round(((h.breakdown?.time ?? 0)) * 100)}%` }} /><i style={{ width: `${Math.round(((h.breakdown?.beds ?? 0)) * 100)}%` }} /><i style={{ width: `${Math.round(((h.breakdown?.facility ?? 0)) * 100)}%` }} /></div><small>{(h.facilities ?? []).join(", ")}</small><small>time {h.breakdown?.time ?? 0} · beds {h.breakdown?.beds ?? 0} · facility {h.breakdown?.facility ?? 0} · fresh {h.breakdown?.freshness ?? 0}</small></article>) : <p className="muted">No suitable hospital. Try fewer required facilities.</p>}</div></section>

    <section className="card log"><details open><summary>Event log + persisted history <span>{events.length}</span></summary>{events.slice(0, 30).map((e) => <div className="event" key={`${e.id}-${e.ts}`}><b>{e.type}</b><span>{new Date(e.ts).toLocaleTimeString()}</span><code>{JSON.stringify(e.payload)}</code></div>)}</details></section>

    <footer>Demo only · seeded approximate data · placeholder beds/facilities · simulated GPS/traffic/green-wave · no live feeds · OSRM optional + straight-line fallback · not production.</footer>
  </div>;
}

function Metric({ title, value, hint }: { title: string; value: string; hint?: string }) { return <section className="metric"><span>{title}</span><b>{value}</b>{hint && <small>{hint}</small>}</section>; }
function greenWaveIds(g: Record<string, unknown> | null): string[] { return (((g?.requests as { signal_id?: string }[]) ?? []).map((r) => r.signal_id).filter(Boolean) as string[]); }
function routeLengthM(route: GeoJSON.Feature | null): number | null {
  if (!route?.geometry || route.geometry.type !== "LineString" || route.geometry.coordinates.length < 2) return null;
  const coords = route.geometry.coordinates;
  let total = 0;
  for (let i = 1; i < coords.length; i++) total += haversineM(coords[i - 1], coords[i]);
  return total > 0 ? total : null;
}
function haversineM(a: number[], b: number[]): number {
  const R = 6371000;
  const lat1 = a[1] * Math.PI / 180, lat2 = b[1] * Math.PI / 180;
  const dLat = (b[1] - a[1]) * Math.PI / 180, dLon = (b[0] - a[0]) * Math.PI / 180;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
function routeEnd(route: GeoJSON.Feature | null): LatLon | null { const c = (route?.geometry as GeoJSON.LineString | undefined)?.coordinates; if (!c?.length) return null; const last = c[c.length - 1]; return { lon: last[0], lat: last[1] }; }
function KV({ k, v }: { k: string; v: unknown }) { return <div className="kv"><span>{k}</span><b>{str(v)}</b></div>; }
function HospitalDetail({ h }: { h: HospitalLike | null }) { if (!h) return <p className="muted">No suitable hospital found. Try fewer required facilities.</p>; return <div className="hospitalDetail"><h3>{h.name}</h3><div className="hospitalStats"><span><b>{h.available_beds ?? "—"}</b><small>beds free</small></span><span><b>{h.total_beds ?? "—"}</b><small>total</small></span><span><b>{h.trauma_level ?? "—"}</b><small>trauma</small></span></div><KV k="ICU" v={h.facilities?.includes("ICU") ? "yes" : "no"} /><KV k="Accepting" v={h.accepting === false ? "no" : "yes"} /><p className="chips">{(h.facilities ?? []).slice(0, 12).map((f) => <span key={f}>{f}</span>)}</p></div>; }
