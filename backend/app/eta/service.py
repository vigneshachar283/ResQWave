"""Pure ETA computation. Unit-testable; no I/O.

ETA = now + remaining_time. Remaining time comes from road-network route
remaining duration when available, else distance / effective speed.
Confidence is lowered by stale inputs, noisy speed, or degraded mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.events.schemas import utcnow

DEFAULT_SPEED_MPS = 11.0


@dataclass
class Eta:
    eta: datetime
    eta_updated_at: datetime
    remaining_distance_m: float
    remaining_seconds: float
    confidence: float


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def effective_speed_mps(speed_mps: float | None, default_speed_mps: float = DEFAULT_SPEED_MPS) -> float:
    if speed_mps is not None and speed_mps > 0:
        return speed_mps
    return default_speed_mps


def compute_eta(
    remaining_seconds: float,
    remaining_distance_m: float,
    *,
    now: datetime | None = None,
    confidence: float = 1.0,
) -> Eta:
    now = now or utcnow()
    remaining_seconds = max(0.0, float(remaining_seconds))
    return Eta(
        eta=now + timedelta(seconds=remaining_seconds),
        eta_updated_at=now,
        remaining_distance_m=max(0.0, float(remaining_distance_m)),
        remaining_seconds=remaining_seconds,
        confidence=clamp01(confidence),
    )


def eta_from_remaining_distance(
    remaining_distance_m: float,
    speed_mps: float | None,
    *,
    route_remaining_seconds: float | None = None,
    now: datetime | None = None,
    confidence: float = 1.0,
    default_speed_mps: float = DEFAULT_SPEED_MPS,
) -> Eta:
    """Prefer road-network remaining time; fall back to distance/speed."""
    if route_remaining_seconds is not None:
        remaining_seconds = route_remaining_seconds
    else:
        remaining_seconds = remaining_distance_m / effective_speed_mps(speed_mps, default_speed_mps)
    return compute_eta(remaining_seconds, remaining_distance_m, now=now, confidence=confidence)


def score_confidence(
    *,
    speed_mps: float | None,
    data_age_seconds: float | None,
    degraded: bool = False,
    stale_ttl_seconds: float = 120.0,
) -> float:
    """Heuristic confidence in [0,1] for the ETA."""
    conf = 1.0
    if speed_mps is None or speed_mps <= 0:
        conf -= 0.2  # no live speed -> assumed speed
    if data_age_seconds is not None and data_age_seconds > 0:
        conf -= min(0.4, data_age_seconds / stale_ttl_seconds * 0.4)
    if degraded:
        conf -= 0.3
    return clamp01(conf)
