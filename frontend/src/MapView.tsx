import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";

const RR_NAGAR: [number, number] = [77.5222, 12.8985]; // lon, lat

export type LatLon = { lat: number; lon: number };
export type HospitalMarker = LatLon & { id?: string; name?: string; isDestination?: boolean };
export type SignalMarker = LatLon & { id: string; phase_state?: string; greenWave?: boolean };

export default function MapView({
  ambulance,
  route,
  hospital,
  hospitals = [],
  signals = [],
}: {
  ambulance: LatLon | null;
  route: GeoJSON.Feature | null;
  hospital: LatLon | null;
  hospitals?: HospitalMarker[];
  signals?: SignalMarker[];
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const ambulanceMarker = useRef<maplibregl.Marker | null>(null);
  const hospitalMarker = useRef<maplibregl.Marker | null>(null);
  const hospitalMarkers = useRef<maplibregl.Marker[]>([]);
  const signalMarkers = useRef<maplibregl.Marker[]>([]);

  // init map once
  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [{ id: "osm", type: "raster", source: "osm" }],
      },
      center: RR_NAGAR,
      zoom: 12,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");

    map.on("load", () => {
      map.addSource("route", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "route-line",
        type: "line",
        source: "route",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: { "line-color": "#0b3d5c", "line-width": 5, "line-opacity": 0.85 },
      });
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // ambulance marker
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ambulance) return;
    const lngLat: [number, number] = [ambulance.lon, ambulance.lat];
    if (!ambulanceMarker.current) {
      const el = document.createElement("div");
      el.textContent = "🚑";
      el.style.fontSize = "22px";
      ambulanceMarker.current = new maplibregl.Marker({ element: el }).setLngLat(lngLat).addTo(map);
    } else {
      ambulanceMarker.current.setLngLat(lngLat);
    }
  }, [ambulance]);

  // route line
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !route) return;
    const apply = () => {
      const src = map.getSource("route") as maplibregl.GeoJSONSource | undefined;
      src?.setData(route);
    };
    if (map.isStyleLoaded()) apply();
    else map.once("load", apply);
  }, [route]);

  // destination hospital marker
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hospital) return;
    const lngLat: [number, number] = [hospital.lon, hospital.lat];
    if (!hospitalMarker.current) {
      const el = document.createElement("div");
      el.textContent = "🏥";
      el.style.fontSize = "22px";
      hospitalMarker.current = new maplibregl.Marker({ element: el }).setLngLat(lngLat).addTo(map);
    } else {
      hospitalMarker.current.setLngLat(lngLat);
    }
  }, [hospital]);

  // all hospitals (small markers)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    hospitalMarkers.current.forEach((m) => m.remove());
    hospitalMarkers.current = [];
    for (const h of hospitals) {
      if (typeof h.lat !== "number" || typeof h.lon !== "number") continue;
      const el = document.createElement("div");
      el.style.cssText =
        "width:10px;height:10px;border-radius:50%;background:#c0392b;border:1px solid #fff;box-shadow:0 0 2px rgba(0,0,0,.4)";
      el.title = h.name ?? h.id ?? "hospital";
      hospitalMarkers.current.push(new maplibregl.Marker({ element: el }).setLngLat([h.lon, h.lat]).addTo(map));
    }
  }, [hospitals]);

  // traffic signals (+ green-wave highlight)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    signalMarkers.current.forEach((m) => m.remove());
    signalMarkers.current = [];
    for (const s of signals) {
      if (typeof s.lat !== "number" || typeof s.lon !== "number") continue;
      const color = s.greenWave ? "#1abc9c" : s.phase_state === "GREEN" ? "#27ae60" : s.phase_state === "YELLOW" ? "#f1c40f" : "#e74c3c";
      const el = document.createElement("div");
      el.style.cssText = `width:12px;height:12px;border-radius:3px;background:${color};border:1px solid #fff;box-shadow:0 0 2px rgba(0,0,0,.5);${
        s.greenWave ? "outline:2px solid #1abc9c;outline-offset:1px" : ""
      }`;
      el.title = `signal ${s.id} ${s.phase_state ?? ""}${s.greenWave ? " GREEN-WAVE" : ""}`;
      signalMarkers.current.push(new maplibregl.Marker({ element: el }).setLngLat([s.lon, s.lat]).addTo(map));
    }
  }, [signals]);

  return <div ref={containerRef} style={{ width: "100%", height: 480, borderRadius: 8 }} />;
}
