"""Traffic-signal REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from geoalchemy2.shape import to_shape
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TrafficSignal
from app.db.session import get_db
from app.signals.service import update_signal_status

router = APIRouter(prefix="/api/v1/signals", tags=["signals"])


class SignalStatusUpdate(BaseModel):
    phase_state: str | None = None  # RED | YELLOW | GREEN
    seconds_to_change: float | None = None


@router.get("")
async def list_signals(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """All registered traffic signals (for the map)."""
    rows = (await db.execute(select(TrafficSignal))).scalars().all()
    out = []
    for s in rows:
        try:
            pt = to_shape(s.location)
            lat, lon = pt.y, pt.x
        except Exception:  # noqa: BLE001
            lat, lon = None, None
        out.append(
            {
                "id": s.id,
                "road": s.road,
                "phase_state": s.phase_state,
                "seconds_to_change": s.seconds_to_change,
                "priority_capable": s.priority_capable,
                "lat": lat,
                "lon": lon,
            }
        )
    return out


@router.post("/{signal_id}/status")
async def set_signal_status(
    signal_id: str, update: SignalStatusUpdate, db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    ok = await update_signal_status(
        db, signal_id, phase_state=update.phase_state, seconds_to_change=update.seconds_to_change
    )
    if not ok:
        raise HTTPException(status_code=404, detail="signal not found")
    return {"ok": True}
