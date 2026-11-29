"""PostGIS-backed SQLAlchemy models.

Geometry stored as WGS84 (SRID 4326) `geography` so distance queries are in meters.
Required-facility lists are stored as JSON arrays for portability.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
)
from geoalchemy2 import Geography

from app.db.base import Base


def point_geom(lat: float, lon: float) -> str:
    """PostGIS WKT-with-SRID literal for a lon/lat point."""
    return f"SRID=4326;POINT({lon} {lat})"


class Ambulance(Base):
    __tablename__ = "ambulances"

    id = Column(String, primary_key=True)
    callsign = Column(String, nullable=True)
    status = Column(String, default="AVAILABLE", nullable=False)
    current_location = Column(Geography(geometry_type="POINT", srid=4326), nullable=True)
    heading_deg = Column(Float, nullable=True)
    speed_mps = Column(Float, nullable=True)
    last_seen = Column(DateTime(timezone=True), nullable=True)


class Telemetry(Base):
    """Append-only raw GPS pings."""

    __tablename__ = "telemetry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ambulance_id = Column(String, index=True, nullable=False)
    ts = Column(DateTime(timezone=True), index=True, nullable=False)
    location = Column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    speed_mps = Column(Float, nullable=True)
    heading_deg = Column(Float, nullable=True)
    accuracy_m = Column(Float, nullable=True)


class Trip(Base):
    __tablename__ = "trips"

    id = Column(String, primary_key=True)
    ambulance_id = Column(String, index=True, nullable=False)
    patient_case = Column(JSON, default=dict, nullable=False)
    required_facilities = Column(JSON, default=list, nullable=False)
    state = Column(String, default="CREATED", index=True, nullable=False)
    destination_hospital_id = Column(String, nullable=True)
    current_route = Column(JSON, nullable=True)  # GeoJSON LineString + meta
    eta = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    location = Column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    trauma_level = Column(Integer, nullable=True)
    facilities = Column(JSON, default=list, nullable=False)
    total_beds = Column(Integer, default=0, nullable=False)
    available_beds = Column(Integer, default=0, nullable=False)
    icu_available = Column(Boolean, default=False, nullable=False)
    accepting = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=True)


class TrafficSignal(Base):
    __tablename__ = "traffic_signals"

    id = Column(String, primary_key=True)
    location = Column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    road = Column(String, nullable=True)
    controller_id = Column(String, nullable=True)
    phase_state = Column(String, default="RED", nullable=False)
    seconds_to_change = Column(Float, nullable=True)
    priority_capable = Column(Boolean, default=False, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=True)


class EventRow(Base):
    """Append-only audit trail of recalculations, reassessments, switches, etc."""

    __tablename__ = "events"

    id = Column(String, primary_key=True)
    type = Column(String, index=True, nullable=False)
    ts = Column(DateTime(timezone=True), index=True, nullable=False)
    trip_id = Column(String, index=True, nullable=True)
    payload = Column(JSON, default=dict, nullable=False)


class RouteHistory(Base):
    __tablename__ = "route_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trip_id = Column(String, index=True, nullable=False)
    route = Column(JSON, nullable=True)
    reason = Column(String, nullable=True)
    ts = Column(DateTime(timezone=True), nullable=True)
