import { useEffect, useRef, useState } from "react";
import MapView, { type HospitalMarker, type LatLon, type SignalMarker } from "./MapView";

// Live event shape mirrors backend app.events.schemas.Event
type ResQEvent = {
  id: string;
  type: string;
  ts: string;
  trip_id: string | null;
  payload: Record<string, unknown>;
};

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";
const WS_URL = import.meta.env.VITE_WS_URL ?? "ws://localhost:8000/api/v1/ws";

type Hospital = HospitalMarker & { available_beds?: number; accepting?: boolean };
type Signal = SignalMarker & { road?: string; seconds_to_change?: number; priority_capable?: boolean };

export default function App() {
  const [events, setEvents] = useState<ResQEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [ambulance, setAmbulance] = useState<LatLon | null>(null);
  const [eta, setEta] = useState<Record<string, unknown> | null>(null);
  const [greenWave, setGreenWave] = useState<Record<string, unknown> | null>(null);
  const [hospital, setHospital] = useState<Record<string, unknown> | null>(null);
  const [route, setRoute] = useState<GeoJSON.Feature | null>(null);
  const [tripId, setTripId] = useState<string | null>(null);
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [signals, setSignals] = useState<Signal[]>([]);
  const logRef = useRef<HTMLDivElement>(null);

  // load static map data
  useEffect(() => {
    fetch(`${API_BASE}/api/v1/hospitals`).then((r) => r.json()).then((h: Hospital[]) => setHospitals(h)).catch(() => {});
    fetch(`${API_BASE}/api/v1/signals`).then((r) => r.json()).then((s: Signal[]) => setSignals(s)).catch(() => {});
  }, []);

  // live events
  useEffect(() => {
    const ws = new WebSocket(WS_URL);
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onmessage = (msg) => {
      const evt: ResQEvent = JSON.parse(msg.data);
      setEvents((prev) => [evt, ...prev].slice(0, 100));
      if (evt.trip_id) setTripId(evt.trip_id);
      switch (evt.type) {
        case "AMBULANCE_UPDATE": {
          const p = evt.payload as { lat?: number; lon?: number };
          if (typeof p.lat === "number" && typeof p.lon === "number") setAmbulance({ lat: p.lat, lon: p.lon });
          break;
        }
        case "ETA_UPDATED":
          setEta(evt.payload);
          break;
        case "GREEN_WAVE_UPDATE":
          setGreenWave(evt.payload);
          break;
        case "HOSPITAL_CHANGED":
          setHospital(evt.payload);
          fetch(`${API_BASE}/api/v1/hospitals`).then((r) => r.json()).then((h: Hospital[]) => setHospitals(h)).catch(() => {});
          break;
        case "SIGNAL_UPDATE":
          fetch(`${API_BASE}/api/v1/signals`).then((r) => r.json()).then((s: Signal[]) => setSignals(s)).catch(() => {});
          break;
        case "ROUTE_UPDATED": {
          const id = evt.trip_id;
          if (id) {
            fetch(`${API_BASE}/api/v1/trips/${id}/route`).then((r) => r.json()).then((rt) => setRoute(rt as GeoJSON.Feature)).catch(() => {});
          }
          break;
        }
        default:
          break;
      }
    };
    return () => ws.close();
  }, []);

  // initial route load once we know the trip
  useEffect(() => {
    if (!tripId) return;
    fetch(`${API_BASE}/api/v1/trips/${tripId}/route`).then((r) => r.json()).then((rt) => setRoute(rt as GeoJSON.Feature)).catch(() => {});
  }, [tripId]);

  // destination hospital = last point of route (route ends at hospital)
  const hospitalLatLon: LatLon | null = (() => {
    const coords = (route?.geometry as GeoJSON.LineString | undefined)?.coordinates;
    if (coords && coords.length >= 1) {
      const last = coords[coords.length - 1];
      return { lon: last[0], lat: last[1] };
    }
    return null;
  })();

  // green-wave signal ids from GREEN_WAVE_UPDATE
  const greenWaveIds: string[] = (() => {
    const reqs = (greenWave as { requests?: { signal_id?: string }[] } | null)?.requests ?? [];
    return reqs.map((r) => r.signal_id).filter((x): x is string => Boolean(x));
  })();
  const signalMarkers: SignalMarker[] = signals.map((s) => ({ ...s, greenWave: greenWaveIds.includes(s.id) }));

  return (
    <div style={{ fontFamily: "system-ui, sans-serif", margin: 0 }}>
      <header style={{ padding: "12px 16px", background: "#0b3d5c", color: "white" }}>
        <h1 style={{ margin: 0, fontSize: 20 }}>🚑 ResQWave — Centralized Dashboard</h1>
        <div style={{ fontSize: 12, opacity: 0.85 }}>
          WebSocket {connected ? "connected" : "disconnected"} · {events.length} events
          {tripId ? ` · trip ${tripId.slice(0, 8)}` : ""}
        </div>
      </header>

      <main style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 12, padding: 12 }}>
        <section style={{ border: "1px solid #ddd", borderRadius: 8, padding: 12 }}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Live Map · RR Nagar, Bangalore</h2>
          <MapView
            ambulance={ambulance}
            route={route}
            hospital={hospitalLatLon}
            hospitals={hospitals}
            signals={signalMarkers}
          />
          <p style={{ color: "#666", fontSize: 12, marginBottom: 0 }}>
            🚑 ambulance · blue line = route · 🏥 destination · red dots = hospitals · squares = traffic signals
            (green = GREEN · teal = green-wave) · {hospitals.length} hospitals · {signals.length} signals
          </p>
        </section>

        <aside style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Panel title="ETA (objective 7)" data={eta} />
          <Panel title="Hospital (objective 3 + 6)" data={hospital} />
          <Panel title="Green-wave (objective 4)" data={greenWave} />
        </aside>
      </main>

      <section style={{ padding: 12 }}>
        <h2 style={{ fontSize: 16 }}>Event log (objective 8)</h2>
        <div ref={logRef} style={{ maxHeight: 240, overflow: "auto", border: "1px solid #eee", borderRadius: 8 }}>
          {events.map((e) => (
            <div key={e.id} style={{ padding: "4px 8px", borderBottom: "1px solid #f3f3f3", fontSize: 12 }}>
              <strong>{e.type}</strong> <span style={{ color: "#888" }}>{new Date(e.ts).toLocaleTimeString()}</span>{" "}
              <code>{JSON.stringify(e.payload)}</code>
            </div>
          ))}
          {events.length === 0 && <div style={{ padding: 8, color: "#999", fontSize: 12 }}>No events yet…</div>}
        </div>
      </section>
    </div>
  );
}

function Panel({ title, data }: { title: string; data: Record<string, unknown> | null }) {
  return (
    <div style={{ border: "1px solid #ddd", borderRadius: 8, padding: 12 }}>
      <h3 style={{ marginTop: 0, fontSize: 14 }}>{title}</h3>
      <pre style={pre}>{data ? JSON.stringify(data, null, 2) : "—"}</pre>
    </div>
  );
}

const pre: React.CSSProperties = {
  background: "#f7f7f7",
  padding: 8,
  borderRadius: 6,
  fontSize: 11,
  overflow: "auto",
  margin: 0,
};
