"""Hospital service: load candidates, add road-network ETA, rank (objective 3)."""

from __future__ import annotations

from datetime import datetime

from geoalchemy2.shape import to_shape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Hospital
from app.hospitals.scoring import HospitalCandidate, ScoredHospital, Weights, rank
from app.routing.geometry import haversine_m
from app.routing.service import RoutingService, routing_service


def _to_candidate(h: Hospital) -> HospitalCandidate | None:
    try:
        pt = to_shape(h.location)
        lon, lat = pt.x, pt.y
    except Exception:  # noqa: BLE001
        return None
    return HospitalCandidate(
        id=h.id,
        name=h.name,
        lat=lat,
        lon=lon,
        available_beds=h.available_beds or 0,
        total_beds=h.total_beds or 0,
        facilities=frozenset((h.facilities or [])),
        trauma_level=h.trauma_level,
        accepting=bool(h.accepting),
        updated_at=h.updated_at,
    )


async def recommend(
    db: AsyncSession,
    *,
    lat: float,
    lon: float,
    required_facilities: set[str] | None = None,
    limit: int = 5,
    routing: RoutingService | None = None,
    now: datetime | None = None,
) -> list[ScoredHospital]:
    required = required_facilities or set()
    routing = routing or routing_service

    rows = (await db.execute(select(Hospital).where(Hospital.accepting.is_(True)))).scalars().all()
    candidates = [c for h in rows if (c := _to_candidate(h)) is not None]

    # hard-filter cheaply before spending routing calls
    prelim = [c for c in candidates if required.issubset(c.facilities) and c.available_beds >= 1]
    if not prelim:
        return []

    # road-network ETA via OSRM table; haversine fallback
    table = await routing.table([(lat, lon)], [(c.lat, c.lon) for c in prelim])
    for i, c in enumerate(prelim):
        dur = None
        if table and table.durations and table.durations[0] and table.durations[0][i] is not None:
            dur = table.durations[0][i]
        if dur is not None:
            c.eta_minutes = dur / 60.0
        else:
            dist = haversine_m((lat, lon), (c.lat, c.lon))
            c.eta_minutes = routing.estimate_eta_seconds(dist) / 60.0

    weights = Weights(
        w_time=settings.w_time, w_beds=settings.w_beds, w_fac=settings.w_fac, w_fresh=settings.w_fresh
    )
    scored = rank(
        prelim,
        required,
        weights=weights,
        freshness_ttl_seconds=settings.freshness_ttl_seconds,
        now=now,
    )
    return scored[:limit]
