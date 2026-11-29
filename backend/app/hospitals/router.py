"""Hospital REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2.shape import to_shape
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Hospital
from app.db.session import get_db
from app.events.schemas import utcnow
from app.hospitals.scoring import ScoredHospital
from app.hospitals.service import recommend

router = APIRouter(prefix="/api/v1/hospitals", tags=["hospitals"])


class HospitalOut(BaseModel):
    id: str
    name: str
    trauma_level: int | None
    facilities: list[str]
    total_beds: int
    available_beds: int
    icu_available: bool
    accepting: bool
    lat: float | None = None
    lon: float | None = None


class ScoredHospitalOut(BaseModel):
    id: str
    name: str
    score: float
    eta_minutes: float | None
    available_beds: int
    facilities: list[str]
    breakdown: dict[str, float]


class AvailabilityUpdate(BaseModel):
    available_beds: int | None = None
    icu_available: bool | None = None
    accepting: bool | None = None
    total_beds: int | None = None
    facilities: list[str] | None = None


def _to_out(h: Hospital) -> HospitalOut:
    try:
        pt = to_shape(h.location)
        lat, lon = pt.y, pt.x
    except Exception:  # noqa: BLE001
        lat, lon = None, None
    return HospitalOut(
        id=h.id,
        name=h.name,
        trauma_level=h.trauma_level,
        facilities=h.facilities or [],
        total_beds=h.total_beds,
        available_beds=h.available_beds,
        icu_available=h.icu_available,
        accepting=h.accepting,
        lat=lat,
        lon=lon,
    )


def _to_scored_out(s: ScoredHospital) -> ScoredHospitalOut:
    return ScoredHospitalOut(
        id=s.candidate.id,
        name=s.candidate.name,
        score=s.score,
        eta_minutes=round(s.candidate.eta_minutes, 2) if s.candidate.eta_minutes is not None else None,
        available_beds=s.candidate.available_beds,
        facilities=sorted(s.candidate.facilities),
        breakdown=s.breakdown,
    )


@router.get("", response_model=list[HospitalOut])
async def list_hospitals(db: AsyncSession = Depends(get_db)) -> list[HospitalOut]:
    rows = (await db.execute(select(Hospital))).scalars().all()
    return [_to_out(h) for h in rows]


@router.get("/recommend", response_model=list[ScoredHospitalOut])
async def recommend_hospitals(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    require: list[str] = Query(default=[]),
    limit: int = Query(default=5, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[ScoredHospitalOut]:
    """Ranked hospital recommendation from a location (objective 3)."""
    required = {r.strip().upper() for r in require if r.strip()}
    scored = await recommend(db, lat=lat, lon=lon, required_facilities=required, limit=limit)
    return [_to_scored_out(s) for s in scored]


@router.get("/{hospital_id}", response_model=HospitalOut)
async def get_hospital(hospital_id: str, db: AsyncSession = Depends(get_db)) -> HospitalOut:
    h = (await db.execute(select(Hospital).where(Hospital.id == hospital_id))).scalar_one_or_none()
    if h is None:
        raise HTTPException(status_code=404, detail="hospital not found")
    return _to_out(h)


@router.patch("/{hospital_id}/availability", response_model=HospitalOut)
async def update_availability(
    hospital_id: str, update: AvailabilityUpdate, db: AsyncSession = Depends(get_db)
) -> HospitalOut:
    """Update beds/facilities; drives mid-journey reassessment (objective 6)."""
    h = (await db.execute(select(Hospital).where(Hospital.id == hospital_id))).scalar_one_or_none()
    if h is None:
        raise HTTPException(status_code=404, detail="hospital not found")
    if update.available_beds is not None:
        h.available_beds = update.available_beds
    if update.icu_available is not None:
        h.icu_available = update.icu_available
    if update.accepting is not None:
        h.accepting = update.accepting
    if update.total_beds is not None:
        h.total_beds = update.total_beds
    if update.facilities is not None:
        h.facilities = update.facilities
    h.updated_at = utcnow()
    await db.commit()
    return _to_out(h)
