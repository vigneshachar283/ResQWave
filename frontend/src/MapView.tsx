import { memo, useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";

const RR_NAGAR: [number, number] = [77.5222, 12.8985];
export type LatLon = { lat: number; lon: number };
export type HospitalMarker = LatLon & { id?: string; name?: string; isDestination?: boolean };
export type SignalMarker = LatLon & { id: string; phase_state?: string; current_phase?: string; greenWave?: boolean; road?: string; seconds_to_change?: number; priority_capable?: boolean };

function fitKey(route: GeoJSON.Feature): string {
  if (!route.geometry || route.geometry.type !== "LineString" || route.geometry.coordinates.length < 2) return "";
  const c = route.geometry.coordinates;
  return `${c.length}:${c[0][0]},${c[0][1]}:${c[c.length - 1][0]},${c[c.length - 1][1]}`;
}

function fitRoute(map: maplibregl.Map, route: GeoJSON.Feature) {
  if (!route.geometry || route.geometry.type !== "LineString" || route.geometry.coordinates.length < 2) return;
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  for (const [lon, lat] of route.geometry.coordinates) {
    minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon);
    minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
  }
  map.fitBounds([[minLon, minLat], [maxLon, maxLat]], { padding: 60, maxZoom: 15, duration: 500 });
}

function MapView({ ambulance, route, hospital, hospitals = [], signals = [], onSelectLocation }: {
  ambulance: LatLon | null; route: GeoJSON.Feature | null; hospital: LatLon | null; hospitals?: HospitalMarker[]; signals?: SignalMarker[]; onSelectLocation?: (loc: LatLon) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null); const mapRef = useRef<maplibregl.Map | null>(null);
  const ambulanceMarker = useRef<maplibregl.Marker | null>(null); const hospitalMarker = useRef<maplibregl.Marker | null>(null);
  const hospitalMarkers = useRef<maplibregl.Marker[]>([]); const signalMarkers = useRef<maplibregl.Marker[]>([]); const clickRef = useRef(onSelectLocation); const lastFitKey = useRef<string>("");
  useEffect(() => { clickRef.current = onSelectLocation; }, [onSelectLocation]);

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({ container: containerRef.current, style: { version: 8, sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, attribution: "© OpenStreetMap contributors" } }, layers: [{ id: "osm", type: "raster", source: "osm" }] }, center: RR_NAGAR, zoom: 12 });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-left");
    map.getCanvas().style.cursor = "crosshair";
    map.getCanvas().setAttribute("aria-label", "Click map to choose ambulance start");
    map.on("load", () => { map.addSource("route", { type: "geojson", data: { type: "FeatureCollection", features: [] } }); map.addLayer({ id: "route-line", type: "line", source: "route", layout: { "line-join": "round", "line-cap": "round" }, paint: { "line-color": "#0b6bcb", "line-width": 6, "line-opacity": 0.88 } }); });
    map.on("click", (e) => clickRef.current?.({ lat: e.lngLat.lat, lon: e.lngLat.lng }));
    mapRef.current = map; return () => { map.remove(); mapRef.current = null; };
  }, []);

  useEffect(() => { const map = mapRef.current; if (!map || !ambulance) return; const p: [number, number] = [ambulance.lon, ambulance.lat]; if (!ambulanceMarker.current) { const el = document.createElement("div"); el.textContent = "🚑"; el.className = "marker"; ambulanceMarker.current = new maplibregl.Marker({ element: el }).setLngLat(p).addTo(map); } else ambulanceMarker.current.setLngLat(p); }, [ambulance]);
  useEffect(() => { const map = mapRef.current; if (!map || !route) return; const apply = () => { if (!route.geometry) return; (map.getSource("route") as maplibregl.GeoJSONSource | undefined)?.setData(route); const key = fitKey(route); if (key && key !== lastFitKey.current) { lastFitKey.current = key; fitRoute(map, route); } }; if (map.isStyleLoaded()) apply(); else map.once("load", apply); }, [route]);
  useEffect(() => { const map = mapRef.current; if (!map || !hospital) return; const p: [number, number] = [hospital.lon, hospital.lat]; if (!hospitalMarker.current) { const el = document.createElement("div"); el.textContent = "🏥"; el.className = "marker"; hospitalMarker.current = new maplibregl.Marker({ element: el }).setLngLat(p).addTo(map); } else hospitalMarker.current.setLngLat(p); }, [hospital]);
  useEffect(() => { const map = mapRef.current; if (!map) return; hospitalMarkers.current.forEach((m) => m.remove()); hospitalMarkers.current = []; for (const h of hospitals) { if (typeof h.lat !== "number" || typeof h.lon !== "number") continue; const el = document.createElement("div"); el.className = "dot hospital"; el.title = h.name ?? h.id ?? "hospital"; hospitalMarkers.current.push(new maplibregl.Marker({ element: el }).setLngLat([h.lon, h.lat]).addTo(map)); } }, [hospitals]);
  useEffect(() => { const map = mapRef.current; if (!map) return; signalMarkers.current.forEach((m) => m.remove()); signalMarkers.current = []; for (const s of signals) { if (typeof s.lat !== "number" || typeof s.lon !== "number") continue; const el = document.createElement("div"); el.className = `signal ${s.phase_state === "GREEN" ? "green" : s.phase_state === "YELLOW" ? "yellow" : "red"} ${s.greenWave ? "wave" : ""}`; el.title = `${s.id} ${s.phase_state ?? ""}`; signalMarkers.current.push(new maplibregl.Marker({ element: el }).setLngLat([s.lon, s.lat]).addTo(map)); } }, [signals]);

  return <div ref={containerRef} className="map" role="application" aria-label="ResQWave live map" />;
}

export default memo(MapView);
