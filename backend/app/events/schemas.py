"""Event types and envelope shared across services and the WebSocket gateway."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventType(str, Enum):
    AMBULANCE_UPDATE = "AMBULANCE_UPDATE"
    TRIP_STATE = "TRIP_STATE"
    ROUTE_UPDATED = "ROUTE_UPDATED"
    ETA_UPDATED = "ETA_UPDATED"
    HOSPITAL_CHANGED = "HOSPITAL_CHANGED"
    SIGNAL_UPDATE = "SIGNAL_UPDATE"
    GREEN_WAVE_UPDATE = "GREEN_WAVE_UPDATE"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Event(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: EventType
    ts: datetime = Field(default_factory=utcnow)
    trip_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
