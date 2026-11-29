"""Trip REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from geoalchemy2.shape import to_shape
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Ambulance, Trip, point_geom
from app.db.session import get_db
from app.events.schemas import utcnow
from app.hospitals.router import ScoredHospitalOut, _to_scored_out
from app.trips.service import trip_service

router = APIRouter(prefix="/api/v1/trips", tags=["trips"])


class CreateTripIn(BaseModel):
    ambulance_id: str
    required_facilities: list[str] = Field(default_factory=list)
    patient_case: dict = Field(default_factory=dict)
    # if not supplied, current ambulance location is used
    lat: float | None = None
    lon: float | None = None


class TripOut(BaseModel):
    id: str
    ambulance_id: str
    state: str
    destination_hospital_id: str | None
    required_facilities: list[str]
    eta: str | None
    current_route: dict | None
    recommendations: list[ScoredHospitalOut] = Field(default_factory=list)


def _to_out(t: Trip) -> TripOut:
    return TripOut(
        id=t.id,
        ambulance_id=t.ambulance_id,
        state=t.state,
        destination_hospital_id=t.destination_hospital_id,
        required_facilities=t.required_facilities or [],
        eta=t.eta.isoformat() if t.eta else None,
        current_route=t.current_route,
        recommendations=[_to_scored_out(s) for s in getattr(t, "recommendations", [])],
    )


async def _trip_or_404(db: AsyncSession, trip_id: str) -> Trip:
    trip = await trip_service.get_trip(db, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="trip not found")
    return trip


async def _ambulance_latlon(db: AsyncSession, ambulance_id: str) -> tuple[float, float]:
    amb = (await db.execute(select(Ambulance).where(Ambulance.id == ambulance_id))).scalar_one_or_none()
    if amb is None or amb.current_location is None:
        raise HTTPException(status_code=400, detail="ambulance has no known location")
    pt = to_shape(amb.current_location)
    return (pt.y, pt.x)


@router.post("", response_model=TripOut)
async def create_trip(payload: CreateTripIn, db: AsyncSession = Depends(get_db)) -> TripOut:
    amb = (await db.execute(select(Ambulance).where(Ambulance.id == payload.ambulance_id))).scalar_one_or_none()
    if amb is None:
        amb = Ambulance(id=payload.ambulance_id, callsign=payload.ambulance_id, status="ON_TRIP")
        db.add(amb)

    if payload.lat is not None and payload.lon is not None:
        lat, lon = payload.lat, payload.lon
    else:
        lat, lon = await _ambulance_latlon(db, payload.ambulance_id)

    # Small-scale demo: POST /trips updates the ambulance location itself.
    amb.current_location = point_geom(lat, lon)  # type: ignore[assignment]
    amb.last_seen = utcnow()
    amb.speed_mps = 11
    amb.status = "ON_TRIP"
    await db.commit()

    trip = await trip_service.create_trip(
        db,
        ambulance_id=payload.ambulance_id,
        ambulance_lat=lat,
        ambulance_lon=lon,
        required_facilities=payload.required_facilities,
        patient_case=payload.patient_case,
    )
    return _to_out(trip)


@router.get("/{trip_id}", response_model=TripOut)
async def get_trip(trip_id: str, db: AsyncSession = Depends(get_db)) -> TripOut:
    return _to_out(await _trip_or_404(db, trip_id))


@router.post("/{trip_id}/reassess", response_model=TripOut)
async def reassess(trip_id: str, db: AsyncSession = Depends(get_db)) -> TripOut:
    trip = await _trip_or_404(db, trip_id)
    lat, lon = await _ambulance_latlon(db, trip.ambulance_id)
    await trip_service.force_reassess(db, trip, lat, lon, None)
    return _to_out(trip)


@router.post("/{trip_id}/recalculate", response_model=TripOut)
async def recalculate(trip_id: str, db: AsyncSession = Depends(get_db)) -> TripOut:
    trip = await _trip_or_404(db, trip_id)
    lat, lon = await _ambulance_latlon(db, trip.ambulance_id)
    await trip_service.recalculate(db, trip, lat, lon, None, reason="manual")
    return _to_out(trip)


@router.get("/{trip_id}/route")
async def get_route(trip_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    trip = await _trip_or_404(db, trip_id)
    return trip.current_route or {}


@router.get("/{trip_id}/eta")
async def get_eta(trip_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    trip = await _trip_or_404(db, trip_id)
    return {"trip_id": trip.id, "eta": trip.eta.isoformat() if trip.eta else None}


@router.get("/{trip_id}/signals")
async def get_trip_signals(trip_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    trip = await _trip_or_404(db, trip_id)
    lat, lon = await _ambulance_latlon(db, trip.ambulance_id)
    route = trip.current_route or {}
    if not route:
        return {"upcoming": [], "green_wave": {"active": False, "requests": []}}
    from app.signals.service import upcoming_signals

    upcoming, plan = await upcoming_signals(
        db,
        route_geojson=route,
        ambulance_latlon=(lat, lon),
        speed_mps=settings.fallback_speed_mps,
        trip_id=trip.id,
    )
    return {
        "upcoming": [u.__dict__ for u in upcoming],
        "green_wave": {
            "active": plan.active,
            "suggested_speed_mps": plan.suggested_speed_mps,
            "requests": [r.__dict__ for r in plan.requests],
        },
    }
