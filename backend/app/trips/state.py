"""Trip state machine."""

from __future__ import annotations

from enum import Enum


class TripState(str, Enum):
    CREATED = "CREATED"
    EN_ROUTE = "EN_ROUTE"
    REASSESSING = "REASSESSING"
    ARRIVED = "ARRIVED"
    CANCELLED = "CANCELLED"


TRANSITIONS: dict[TripState, set[TripState]] = {
    TripState.CREATED: {TripState.EN_ROUTE, TripState.CANCELLED},
    TripState.EN_ROUTE: {TripState.REASSESSING, TripState.ARRIVED, TripState.CANCELLED},
    TripState.REASSESSING: {TripState.EN_ROUTE, TripState.CANCELLED},
    TripState.ARRIVED: set(),
    TripState.CANCELLED: set(),
}


def can_transition(current: TripState, new: TripState) -> bool:
    if current == new:
        return True
    return new in TRANSITIONS.get(current, set())


def coerce_state(value: str | TripState) -> TripState:
    return value if isinstance(value, TripState) else TripState(str(value))
