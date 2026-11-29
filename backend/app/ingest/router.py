"""Ingest API: ambulance GPS, hospital availability, signal status."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Ambulance, Telemetry, point_geom
from app.db.session import get_db
from app.events.bus import bus
from app.events.schemas import Event, EventType, utcnow
from app.ingest.schemas import TelemetryAck, TelemetryIn
from app.trips.service import trip_service

log = logging.getLogger("resqwave.ingest")

router = APIRouter(prefix="/api/v1", tags=["ingest"])


@router.post("/telemetry", response_model=TelemetryAck)
async def ingest_telemetry(
    payload: TelemetryIn, db: AsyncSession = Depends(get_db)
) -> TelemetryAck:
    """Receive an ambulance GPS ping (objective 1).

    Appends raw telemetry, updates latest ambulance state, publishes
    AMBULANCE_UPDATE, and drives the per-trip monitoring loop (objective 5).
    """
    geom = point_geom(payload.lat, payload.lon)

    result = await db.execute(select(Ambulance).where(Ambulance.id == payload.ambulance_id))
    ambulance = result.scalar_one_or_none()
    if ambulance is None:
        ambulance = Ambulance(id=payload.ambulance_id, status="ON_TRIP")
        db.add(ambulance)

    ambulance.current_location = geom  # type: ignore[assignment]
    ambulance.speed_mps = payload.speed_mps
    ambulance.heading_deg = payload.heading_deg
    ambulance.last_seen = payload.ts

    db.add(
        Telemetry(
            ambulance_id=payload.ambulance_id,
            ts=payload.ts,
            location=geom,
            speed_mps=payload.speed_mps,
            heading_deg=payload.heading_deg,
            accuracy_m=payload.accuracy_m,
        )
    )
    await db.commit()

    await bus.publish(
        Event(
            type=EventType.AMBULANCE_UPDATE,
            payload={
                "ambulance_id": payload.ambulance_id,
                "ts": payload.ts.isoformat(),
                "lat": payload.lat,
                "lon": payload.lon,
                "speed_mps": payload.speed_mps,
                "heading_deg": payload.heading_deg,
            },
        )
    )

    # Drive continuous monitoring + recalculation + reassessment (objectives 5, 6, 7).
    try:
        await trip_service.on_telemetry(
            db,
            ambulance_id=payload.ambulance_id,
            lat=payload.lat,
            lon=payload.lon,
            speed_mps=payload.speed_mps,
            ts=payload.ts,
        )
    except Exception as exc:  # noqa: BLE001 - never fail ingest because monitoring hiccuped
        log.warning("monitoring hook error: %s", exc)

    return TelemetryAck(
        ambulance_id=payload.ambulance_id,
        accepted=True,
        last_seen=ambulance.last_seen or utcnow(),
    )
