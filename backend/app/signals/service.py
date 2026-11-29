"""Traffic-signal service: registry, upcoming-signal query, green-wave trigger."""

from __future__ import annotations

from geoalchemy2.shape import to_shape
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import TrafficSignal, point_geom
from app.events.bus import bus
from app.events.schemas import Event, EventType, utcnow
from app.routing.geometry import distance_along_route_m
from app.signals.greenwave import GreenWavePlan, UpcomingSignal, compute_greenwave


def _signal_latlon(sig: TrafficSignal) -> tuple[float, float]:
    pt = to_shape(sig.location)
    return (pt.y, pt.x)  # (lat, lon)


async def upcoming_signals(
    db: AsyncSession,
    *,
    route_geojson: dict,
    ambulance_latlon: tuple[float, float],
    speed_mps: float,
    corridor_m: float | None = None,
    trip_id: str | None = None,
) -> tuple[list[UpcomingSignal], GreenWavePlan]:
    """Find signals within `corridor_m` of the route ahead, ordered along it, + green-wave.

    Uses PostGIS ST_DWithin to narrow candidates, then orders by distance-along-route.
    """
    corridor_m = corridor_m if corridor_m is not None else settings.signal_corridor_m
    speed = speed_mps if speed_mps and speed_mps > 0 else settings.fallback_speed_mps

    # route line as PostGIS geography for the ST_DWithin filter
    route_wkt = _route_to_wkt(route_geojson)
    sql = text(
        """
        SELECT id, phase_state, seconds_to_change, priority_capable, controller_id,
               ST_Y(location::geometry) AS lat, ST_X(location::geometry) AS lon
        FROM traffic_signals
        WHERE ST_DWithin(location, ST_GeomFromText(:route_wkt, 4326)::geography, :corridor_m)
        """
    )
    rows = (await db.execute(sql, {"route_wkt": route_wkt, "corridor_m": corridor_m})).mappings().all()

    amb_along = distance_along_route_m(route_geojson, ambulance_latlon)
    upcoming: list[UpcomingSignal] = []
    for r in rows:
        sig_latlon = (float(r["lat"]), float(r["lon"]))
        along = distance_along_route_m(route_geojson, sig_latlon)
        remaining = along - amb_along
        if remaining < -corridor_m:  # clearly behind
            continue
        tta = max(0.0, remaining) / speed
        upcoming.append(
            UpcomingSignal(
                id=str(r["id"]),
                distance_along_route_m=max(0.0, remaining),
                tta_seconds=tta,
                current_phase=str(r["phase_state"] or "RED"),
                seconds_to_change=r["seconds_to_change"],
                priority_capable=bool(r["priority_capable"]),
                lat=sig_latlon[0],
                lon=sig_latlon[1],
            )
        )

    upcoming.sort(key=lambda s: s.distance_along_route_m)
    plan = compute_greenwave(
        upcoming,
        speed,
        epsilon_s=settings.greenwave_epsilon_s,
        crossing_time_s=settings.crossing_time_s,
    )

    await bus.publish(
        Event(
            type=EventType.GREEN_WAVE_UPDATE,
            trip_id=trip_id,
            payload={
                "active": plan.active,
                "suggested_speed_mps": plan.suggested_speed_mps,
                "requests": [r.__dict__ for r in plan.requests],
                "upcoming_count": len(upcoming),
            },
        )
    )
    return upcoming, plan


def _route_to_wkt(route_geojson: dict) -> str:
    geom = route_geojson.get("geometry", route_geojson)
    coords = geom.get("coordinates") or []
    if len(coords) < 2:
        # degenerate: tiny line so ST_DWithin still runs
        if coords:
            lon, lat = coords[0][0], coords[0][1]
            return f"LINESTRING({lon} {lat}, {lon} {lat})"
        return "LINESTRING(0 0, 0 0)"
    pts = ", ".join(f"{c[0]} {c[1]}" for c in coords if len(c) >= 2)
    return f"LINESTRING({pts})"


async def update_signal_status(
    db: AsyncSession,
    signal_id: str,
    *,
    phase_state: str | None = None,
    seconds_to_change: float | None = None,
    trip_id: str | None = None,
) -> bool:
    sig = (await db.execute(select(TrafficSignal).where(TrafficSignal.id == signal_id))).scalar_one_or_none()
    if sig is None:
        return False
    if phase_state is not None:
        sig.phase_state = phase_state
    if seconds_to_change is not None:
        sig.seconds_to_change = seconds_to_change
    sig.updated_at = utcnow()
    await db.commit()
    await bus.publish(
        Event(
            type=EventType.SIGNAL_UPDATE,
            trip_id=trip_id,
            payload={"signal_id": signal_id, "phase_state": sig.phase_state, "seconds_to_change": sig.seconds_to_change},
        )
    )
    return True


async def register_signal(db: AsyncSession, signal_id: str, lat: float, lon: float, **kwargs) -> None:
    sig = TrafficSignal(id=signal_id, location=point_geom(lat, lon), updated_at=utcnow(), **kwargs)
    db.add(sig)
    await db.commit()

