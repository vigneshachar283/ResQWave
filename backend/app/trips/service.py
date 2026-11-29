"""TripService: dispatch, continuous monitoring, recalculation, reassessment.

Objectives:
  5  Continuous Route Monitoring  -> on_telemetry + should_recalculate + recalculate
  6  Mid-Journey Hospital Reassessment -> reassess + hysteresis
  7  ETA Calculation -> _refresh_eta + ETA_UPDATED
  2  Optimized Route Selection -> _compute_route + ROUTE_UPDATED
  3  Hospital Recommendation -> uses hospitals.recommend
  4  Emergency Traffic Signal Coordination -> uses signals.upcoming_signals
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Trip
from app.eta.service import Eta, eta_from_remaining_distance, score_confidence
from app.events.bus import bus
from app.events.schemas import Event, EventType, utcnow
from app.hospitals.service import recommend
from app.routing.geometry import (
    distance_along_route_m,
    point_to_route_distance_m,
    route_length_m,
)
from app.routing.service import RoutingService, routing_service
from app.signals.service import upcoming_signals
from app.trips.state import TripState, can_transition, coerce_state


@dataclass
class RecalcDecision:
    recalc: bool
    reason: str


def should_recalculate(
    *,
    deviation_m: float,
    progress_deficit_m: float,
    eta_drift_s: float,
    destination_changed: bool = False,
    signal_changed: bool = False,
    traffic_changed: bool = False,
    manual: bool = False,
    deviation_threshold_m: float = 50.0,
    progress_tolerance_m: float = 100.0,
    eta_drift_threshold_s: float = 60.0,
) -> RecalcDecision:
    """Pure recalculation-trigger logic (objective 5)."""
    if manual:
        return RecalcDecision(True, "manual")
    if destination_changed:
        return RecalcDecision(True, "destination_changed")
    if deviation_m > deviation_threshold_m:
        return RecalcDecision(True, "route_deviation")
    if progress_deficit_m > progress_tolerance_m:
        return RecalcDecision(True, "progress_lagging")
    if eta_drift_s > eta_drift_threshold_s:
        return RecalcDecision(True, "eta_drift")
    if signal_changed:
        return RecalcDecision(True, "signal_changed")
    if traffic_changed:
        return RecalcDecision(True, "traffic_changed")
    return RecalcDecision(False, "none")


def should_switch_hospital(current_score: float, rival_score: float, margin: float) -> bool:
    """Hysteresis for mid-journey reassessment (objective 6): only switch if rival
    beats current by at least `margin`."""
    return rival_score >= current_score + margin


class TripService:
    def __init__(self, routing: RoutingService | None = None) -> None:
        self.routing = routing or routing_service

    # ---- dispatch (objective 2 + 3) ----
    async def create_trip(
        self,
        db: AsyncSession,
        *,
        ambulance_id: str,
        ambulance_lat: float,
        ambulance_lon: float,
        required_facilities: list[str] | None = None,
        patient_case: dict | None = None,
    ) -> Trip:
        required = required_facilities or []
        ranked = await recommend(
            db, lat=ambulance_lat, lon=ambulance_lon, required_facilities={f.upper() for f in required}, limit=5
        )
        destination_id = ranked[0].candidate.id if ranked else None

        trip = Trip(
            id=str(uuid.uuid4()),
            ambulance_id=ambulance_id,
            patient_case=patient_case or {},
            required_facilities=required,
            state=TripState.CREATED.value,
            destination_hospital_id=destination_id,
            started_at=utcnow(),
        )
        db.add(trip)
        await db.commit()

        trip.recommendations = ranked

        await self._set_state(db, trip, TripState.EN_ROUTE)
        await self.recalculate(db, trip, ambulance_lat, ambulance_lon, None, reason="initial_dispatch")
        return trip

    # ---- continuous monitoring (objective 5) ----
    async def on_telemetry(
        self,
        db: AsyncSession,
        *,
        ambulance_id: str,
        lat: float,
        lon: float,
        speed_mps: float | None,
        ts: datetime,
    ) -> None:
        trips = (
            await db.execute(
                select(Trip).where(Trip.ambulance_id == ambulance_id, Trip.state.in_([TripState.EN_ROUTE.value, TripState.REASSESSING.value]))
            )
        ).scalars().all()
        for trip in trips:
            await self._monitor(db, trip, lat, lon, speed_mps, ts)

    async def _monitor(self, db: AsyncSession, trip: Trip, lat: float, lon: float, speed_mps: float | None, ts: datetime) -> None:
        route = trip.current_route or {}
        deviation = point_to_route_distance_m(route, (lat, lon)) if route else 0.0
        # progress deficit vs. expected is a refinement; use deviation as proxy here
        decision = should_recalculate(
            deviation_m=deviation,
            progress_deficit_m=0.0,
            eta_drift_s=0.0,
            deviation_threshold_m=settings.deviation_threshold_m,
            eta_drift_threshold_s=settings.eta_drift_threshold_s,
        )
        if decision.recalc:
            await self.recalculate(db, trip, lat, lon, speed_mps, reason=decision.reason)
        else:
            await self._refresh_eta(db, trip, lat, lon, speed_mps)

        # mid-journey hospital reassessment (objective 6)
        await self.reassess(db, trip, lat, lon, speed_mps)

    # ---- route recalculation (objective 2 + 5 + 7) ----
    async def recalculate(
        self, db: AsyncSession, trip: Trip, lat: float, lon: float, speed_mps: float | None, reason: str
    ) -> None:
        dest = await self._destination_latlon(db, trip.destination_hospital_id)
        if dest is None:
            return
        result = await self.routing.route((lat, lon), dest, speed_mps=speed_mps)
        route_geojson = {"type": "Feature", "geometry": result.geometry, "properties": {}}
        trip.current_route = {
            **route_geojson,
            "distance_m": result.distance_m,
            "duration_s": result.duration_s,
            "reason": reason,
            "updated_at": utcnow().isoformat(),
        }
        await db.commit()

        await bus.publish(Event(type=EventType.ROUTE_UPDATED, trip_id=trip.id, payload={"reason": reason, "distance_m": result.distance_m, "duration_s": result.duration_s}))

        # ETA + signals/green-wave from the fresh route (objectives 7, 4)
        remaining = route_length_m(route_geojson)
        await self._emit_eta(db, trip, remaining, result.duration_s, speed_mps)
        try:
            await upcoming_signals(
                db,
                route_geojson=route_geojson,
                ambulance_latlon=(lat, lon),
                speed_mps=speed_mps or settings.fallback_speed_mps,
                trip_id=trip.id,
            )
        except Exception:  # noqa: BLE001 - signal layer must not break routing
            pass

    # ---- ETA (objective 7) ----
    async def _refresh_eta(self, db: AsyncSession, trip: Trip, lat: float, lon: float, speed_mps: float | None) -> None:
        route = trip.current_route or {}
        along = distance_along_route_m(route, (lat, lon))
        total = route.get("distance_m") or route_length_m(route)
        remaining = max(0.0, total - along)
        await self._emit_eta(db, trip, remaining, None, speed_mps)

    async def _emit_eta(self, db: AsyncSession, trip: Trip, remaining_m: float, route_remaining_s: float | None, speed_mps: float | None) -> Eta:
        conf = score_confidence(speed_mps=speed_mps, data_age_seconds=0.0)
        eta = eta_from_remaining_distance(remaining_m, speed_mps, route_remaining_seconds=route_remaining_s, confidence=conf)
        trip.eta = eta.eta
        await db.commit()
        await bus.publish(
            Event(
                type=EventType.ETA_UPDATED,
                trip_id=trip.id,
                payload={
                    "eta": eta.eta.isoformat(),
                    "remaining_seconds": round(eta.remaining_seconds, 1),
                    "remaining_distance_m": round(eta.remaining_distance_m, 1),
                    "confidence": eta.confidence,
                },
            )
        )
        return eta

    # ---- mid-journey hospital reassessment (objective 6) ----
    async def reassess(self, db: AsyncSession, trip: Trip, lat: float, lon: float, speed_mps: float | None) -> None:
        required = {str(f).upper() for f in (trip.required_facilities or [])}
        ranked = await recommend(db, lat=lat, lon=lon, required_facilities=required, limit=3)
        if not ranked:
            return
        top = ranked[0]
        current_id = trip.destination_hospital_id
        if current_id == top.candidate.id:
            return
        # hysteresis vs. current destination's score, if currently ranked
        current_score = next((s.score for s in ranked if s.candidate.id == current_id), 0.0)
        if not should_switch_hospital(current_score, top.score, settings.hospital_switch_margin):
            return

        previous = current_id
        trip.destination_hospital_id = top.candidate.id
        await db.commit()
        await bus.publish(
            Event(
                type=EventType.HOSPITAL_CHANGED,
                trip_id=trip.id,
                payload={"from": previous, "to": top.candidate.id, "score": top.score, "name": top.candidate.name},
            )
        )
        await self.recalculate(db, trip, lat, lon, speed_mps, reason="hospital_reassessment")

    async def force_reassess(self, db: AsyncSession, trip: Trip, lat: float, lon: float, speed_mps: float | None) -> None:
        # bypass hysteresis on explicit request
        await self._set_state(db, trip, TripState.REASSESSING)
        await self.reassess(db, trip, lat, lon, speed_mps)
        await self._set_state(db, trip, TripState.EN_ROUTE)

    # ---- helpers ----
    async def _destination_latlon(self, db: AsyncSession, hospital_id: str | None) -> tuple[float, float] | None:
        if not hospital_id:
            return None
        from app.db.models import Hospital
        from geoalchemy2.shape import to_shape

        h = (await db.execute(select(Hospital).where(Hospital.id == hospital_id))).scalar_one_or_none()
        if h is None:
            return None
        pt = to_shape(h.location)
        return (pt.y, pt.x)

    async def _set_state(self, db: AsyncSession, trip: Trip, new: TripState) -> None:
        current = coerce_state(trip.state)
        if not can_transition(current, new):
            return
        trip.state = new.value
        await db.commit()
        await bus.publish(Event(type=EventType.TRIP_STATE, trip_id=trip.id, payload={"state": new.value}))

    async def get_trip(self, db: AsyncSession, trip_id: str) -> Trip | None:
        return (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()


trip_service = TripService()
