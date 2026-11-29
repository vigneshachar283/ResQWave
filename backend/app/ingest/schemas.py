"""Ingest request/response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TelemetryIn(BaseModel):
    ambulance_id: str
    ts: datetime
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    speed_mps: float | None = Field(default=None, ge=0.0)
    heading_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)


class TelemetryAck(BaseModel):
    ambulance_id: str
    accepted: bool
    last_seen: datetime
