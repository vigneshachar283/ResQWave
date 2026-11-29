"""Green-wave simulation (objective 4)."""

from __future__ import annotations

from app.signals.greenwave import (
    MAX_CORRIDOR_SPEED_MPS,
    MIN_CORRIDOR_SPEED_MPS,
    UpcomingSignal,
    compute_greenwave,
    requested_window,
    seconds_until_change,
)
from datetime import datetime, timedelta, timezone


def test_orders_and_builds_requests():
    sigs = [
        UpcomingSignal(id="b", distance_along_route_m=200, tta_seconds=18, priority_capable=True),
        UpcomingSignal(id="a", distance_along_route_m=100, tta_seconds=9, priority_capable=True),
    ]
    plan = compute_greenwave(sigs, speed_mps=11.0, epsilon_s=3.0, crossing_time_s=5.0)
    assert plan.active is True
    assert [r.signal_id for r in plan.requests] == ["a", "b"]  # ordered along route
    a = plan.requests[0]
    assert a.green_start_s == 6.0  # 9 - 3
    assert a.green_end_s == 14.0  # 9 + 5
    assert a.scheduled_green is True


def test_empty_is_inactive():
    plan = compute_greenwave([], 11.0)
    assert plan.active is False
    assert plan.requests == []
    assert plan.suggested_speed_mps is None


def test_suggested_speed_within_bounds():
    sigs = [
        UpcomingSignal(id="a", distance_along_route_m=0, tta_seconds=0),
        UpcomingSignal(id="b", distance_along_route_m=100, tta_seconds=8),
        UpcomingSignal(id="c", distance_along_route_m=200, tta_seconds=16),
    ]
    plan = compute_greenwave(sigs, 12.5, epsilon_s=3.0, crossing_time_s=5.0)
    assert plan.suggested_speed_mps is not None
    assert MIN_CORRIDOR_SPEED_MPS <= plan.suggested_speed_mps <= MAX_CORRIDOR_SPEED_MPS


def test_requested_window():
    start, end = requested_window(10, epsilon_s=3, crossing_time_s=5)
    assert start == 7 and end == 15


def test_seconds_until_change():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert seconds_until_change(now - timedelta(seconds=2), 5, now) == 3
    assert seconds_until_change(now - timedelta(seconds=99), 5, now) == 0
