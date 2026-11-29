"""Pure simulated green-wave computation. Unit-testable; no I/O.

Given ordered upcoming signals (distance along route + time-to-arrival) and the
ambulance speed, produce per-signal simulated GREEN requests + a suggested
corridor speed so the ambulance reaches consecutive signals on green.

Real deployment would emit NTCIP priority requests to controllers; here the
"controller" is simulated and simply schedules the requested green window.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.events.schemas import utcnow

MIN_CORRIDOR_SPEED_MPS = 5.0
MAX_CORRIDOR_SPEED_MPS = 25.0


@dataclass
class UpcomingSignal:
    id: str
    distance_along_route_m: float  # from ambulance
    tta_seconds: float  # time-to-arrival estimate
    current_phase: str = "RED"
    seconds_to_change: float | None = None
    priority_capable: bool = False
    lat: float | None = None
    lon: float | None = None


@dataclass
class GreenWaveRequest:
    signal_id: str
    arrival_estimate_s: float  # seconds from now until arrival
    green_start_s: float
    green_end_s: float
    scheduled_green: bool


@dataclass
class GreenWavePlan:
    active: bool
    requests: list[GreenWaveRequest] = field(default_factory=list)
    suggested_speed_mps: float | None = None
    generated_at: datetime = field(default_factory=utcnow)


def compute_greenwave(
    signals: list[UpcomingSignal],
    speed_mps: float,
    *,
    epsilon_s: float = 3.0,
    crossing_time_s: float = 5.0,
    now: datetime | None = None,
) -> GreenWavePlan:
    now = now or utcnow()

    ordered = sorted(signals, key=lambda s: s.distance_along_route_m)
    # only signals ahead
    ordered = [s for s in ordered if s.tta_seconds >= 0.0]

    requests: list[GreenWaveRequest] = []
    for s in ordered:
        arrival = s.tta_seconds
        green_start = max(0.0, arrival - epsilon_s)
        green_end = arrival + crossing_time_s
        requests.append(
            GreenWaveRequest(
                signal_id=s.id,
                arrival_estimate_s=round(arrival, 3),
                green_start_s=round(green_start, 3),
                green_end_s=round(green_end, 3),
                scheduled_green=s.priority_capable,
            )
        )

    suggested = _suggested_corridor_speed(ordered, epsilon_s, crossing_time_s, speed_mps)
    active = len(requests) > 0

    return GreenWavePlan(active=active, requests=requests, suggested_speed_mps=suggested, generated_at=now)


def _suggested_corridor_speed(
    ordered: list[UpcomingSignal], epsilon_s: float, crossing_time_s: float, speed_mps: float
) -> float | None:
    """Classic green-wave: pick v* so arrival at next signal lands in its green window.

    v* = seg_dist / t_avail, where t_avail is time from end of current green to
    start of next green. An already-aligned corridor suggests holding current speed.
    """
    if len(ordered) < 2:
        return None
    current = speed_mps if speed_mps and speed_mps > 0 else MIN_CORRIDOR_SPEED_MPS
    best: list[float] = []
    for cur, nxt in zip(ordered, ordered[1:]):
        seg_dist = nxt.distance_along_route_m - cur.distance_along_route_m
        if seg_dist <= 0:
            continue
        # time from end of cur's green to start of nxt's green
        t_avail = (nxt.tta_seconds - epsilon_s) - (cur.tta_seconds + crossing_time_s)
        if t_avail <= 1e-9:
            # already aligned (or impossible); suggest holding current speed
            best.append(current)
            continue
        v = seg_dist / t_avail
        best.append(max(MIN_CORRIDOR_SPEED_MPS, min(MAX_CORRIDOR_SPEED_MPS, v)))
    if not best:
        return None
    return round(sum(best) / len(best), 3)


def requested_window(arrival_estimate_s: float, epsilon_s: float, crossing_time_s: float) -> tuple[float, float]:
    return (max(0.0, arrival_estimate_s - epsilon_s), arrival_estimate_s + crossing_time_s)


def seconds_until_change(updated_at: datetime, seconds_to_change: float, now: datetime | None = None) -> float:
    """Remaining time in current phase, accounting for elapsed time since update."""
    now = now or utcnow()
    elapsed = (now - updated_at).total_seconds()
    return max(0.0, seconds_to_change - elapsed)
