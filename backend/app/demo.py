"""New mock demo endpoints; no changes to existing ResQWave routes.

- Separate server: `uvicorn app.demo_server:app --port 8001`, then `POST :8001/api/v1/demo/start`.
- Current app without editing app.main: `uvicorn app.main:app --port 8000`, then `POST :8000/...` only if included;
  for current app use `python -m app.demo --base-url http://localhost:8000` to drive existing WS via existing APIs.
"""
from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.events.bus import bus
from app.events.schemas import Event, EventType, utcnow

demo_router = APIRouter(prefix="/api/v1/demo", tags=["demo"])

DEFAULT_ORIGIN = (12.9100, 77.5200)
DEFAULT_HOSPITAL = ("hosp-sparsh-rr", "SS Sparsh Hospital RR Nagar", 12.9120, 77.5185)
SIGNAL_IDS = ["sig-1", "sig-2", "sig-3", "sig-4"]

_state = {"running": False, "started_at": None, "trip_id": "mock-demo-trip", "ambulance_id": "AMB-01"}
_task: asyncio.Task | None = None


class DemoStartIn(BaseModel):
    ambulance_id: str = "AMB-01"
    trip_id: str = "mock-demo-trip"
    lat: float = DEFAULT_ORIGIN[0]
    lon: float = DEFAULT_ORIGIN[1]
    hospital_id: str = DEFAULT_HOSPITAL[0]
    hospital_name: str = DEFAULT_HOSPITAL[1]
    hospital_lat: float = DEFAULT_HOSPITAL[2]
    hospital_lon: float = DEFAULT_HOSPITAL[3]
    steps: int = 24
    interval_s: float = 0.35
    emit_greenwave: bool = True
    emit_reassessment: bool = True


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(h)))


async def _publish(type_: EventType, trip_id: str, payload: dict[str, Any]) -> None:
    await bus.publish(Event(type=type_, trip_id=trip_id, payload=payload))


async def _run_mock(config: DemoStartIn) -> None:
    trip_id = config.trip_id
    ambulance_id = config.ambulance_id
    origin = (config.lat, config.lon)
    dest = (config.hospital_lat, config.hospital_lon)
    total_m = _distance_m(origin[0], origin[1], dest[0], dest[1])
    geometry = {"type": "LineString", "coordinates": [[origin[1], origin[0]], [dest[1], dest[0]]]}
    route = {"type": "Feature", "geometry": geometry, "properties": {}, "distance_m": total_m, "duration_s": max(1.0, total_m / 11.0), "reason": "mock_demo", "updated_at": utcnow().isoformat()}

    await _publish(EventType.TRIP_STATE, trip_id, {"state": "EN_ROUTE", "mock": True})
    await _publish(EventType.HOSPITAL_CHANGED, trip_id, {"from": None, "to": config.hospital_id, "name": config.hospital_name, "mock": True})
    await _publish(EventType.ROUTE_UPDATED, trip_id, {"reason": "mock_demo", "distance_m": total_m, "duration_s": route["duration_s"], "mock": True, "route": route})
    await _publish(EventType.ETA_UPDATED, trip_id, {"eta": utcnow().isoformat(), "remaining_seconds": route["duration_s"], "remaining_distance_m": total_m, "confidence": 0.5, "mock": True})

    steps = max(2, min(config.steps, 120))
    for i in range(1, steps + 1):
        if _state.get("running") is False:
            break
        t = i / steps
        lat = _lerp(origin[0], dest[0], t)
        lon = _lerp(origin[1], dest[1], t)
        remaining = max(0.0, total_m * (1 - t))
        eta_seconds = max(0.0, route["duration_s"] * (1 - t))
        now = datetime.now(timezone.utc).isoformat()

        await _publish(EventType.AMBULANCE_UPDATE, trip_id, {"ambulance_id": ambulance_id, "ts": now, "lat": lat, "lon": lon, "speed_mps": 11.0, "heading_deg": None, "mock": True, "trip_id": trip_id})
        await _publish(EventType.ETA_UPDATED, trip_id, {"eta": now, "remaining_seconds": eta_seconds, "remaining_distance_m": remaining, "confidence": 0.5, "mock": True})

        if config.emit_greenwave:
            phase = "GREEN" if i % 3 else "RED"
            sid = SIGNAL_IDS[(i - 1) % len(SIGNAL_IDS)]
            await _publish(EventType.SIGNAL_UPDATE, trip_id, {"signal_id": sid, "phase_state": phase, "seconds_to_change": 5.0, "mock": True})
            await _publish(EventType.GREEN_WAVE_UPDATE, trip_id, {"active": True, "suggested_speed_mps": 11.0, "requests": [{"signal_id": sid, "arrival_estimate_s": max(0.0, 8.0 * (1 - t)), "green_start_s": 0.0, "green_end_s": 5.0, "scheduled_green": True}], "mock": True})

        if config.emit_reassessment and i == max(1, steps // 2):
            await _publish(EventType.REASSESSING if hasattr(EventType, "REASSESSING") else EventType.TRIP_STATE, trip_id, {"state": "REASSESSING", "mock": True})
            await _publish(EventType.TRIP_STATE, trip_id, {"state": "EN_ROUTE", "mock": True})

        await asyncio.sleep(max(0.01, config.interval_s))

    await _publish(EventType.ETA_UPDATED, trip_id, {"eta": utcnow().isoformat(), "remaining_seconds": 0, "remaining_distance_m": 0, "confidence": 0.5, "mock": True})
    await _publish(EventType.AMBULANCE_UPDATE, trip_id, {"ambulance_id": ambulance_id, "ts": utcnow().isoformat(), "lat": dest[0], "lon": dest[1], "speed_mps": 0.0, "mock": True})
    await _publish(EventType.TRIP_STATE, trip_id, {"state": "ARRIVED", "mock": True})
    _state["running"] = False


@demo_router.post("/start")
async def start_mock_demo(config: DemoStartIn | None = None) -> dict[str, Any]:
    """Start a non-destructive mock sequence on this demo server's in-memory WS bus.

    Does not write PostGIS, does not call `POST /trips`, does not recalculate real routes,
    does not drive `app.main` on another port, and does not mutate seeded data.
    """
    global _task
    if _state.get("running"):
        return {"ok": True, "already_running": True, **_state}
    cfg = config or DemoStartIn()
    _state.update({"running": True, "started_at": utcnow().isoformat(), "trip_id": cfg.trip_id, "ambulance_id": cfg.ambulance_id})
    _task = asyncio.create_task(_run_mock(cfg))
    return {"ok": True, "mock": True, "ws": "/api/v1/ws", "events": ["AMBULANCE_UPDATE", "ROUTE_UPDATED", "ETA_UPDATED", "SIGNAL_UPDATE", "GREEN_WAVE_UPDATE", "HOSPITAL_CHANGED", "TRIP_STATE"], **_state}


@demo_router.post("/stop")
async def stop_mock_demo() -> dict[str, Any]:
    _state["running"] = False
    if _task:
        _task.cancel()
    return {"ok": True, "running": False}


@demo_router.get("/status")
async def mock_demo_status() -> dict[str, Any]:
    return {**_state, "mock": True}


@demo_router.get("/sample")
async def mock_demo_sample() -> dict[str, Any]:
    return {"origin": DEFAULT_ORIGIN, "hospital": DEFAULT_HOSPITAL, "signals": SIGNAL_IDS, "note": "mock only; no DB changes; current app untouched"}
