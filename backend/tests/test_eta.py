"""ETA engine (objective 7)."""

from __future__ import annotations

from datetime import datetime, timezone

from app.eta.service import (
    clamp01,
    compute_eta,
    effective_speed_mps,
    eta_from_remaining_distance,
    score_confidence,
)

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def test_compute_eta_adds_seconds():
    e = compute_eta(60, 500, now=NOW)
    assert e.remaining_seconds == 60
    assert e.eta.timestamp() == NOW.timestamp() + 60
    assert e.eta_updated_at == NOW
    assert e.confidence == 1.0


def test_negative_clamped():
    e = compute_eta(-5, -5, now=NOW)
    assert e.remaining_seconds == 0
    assert e.remaining_distance_m == 0
    assert e.eta == NOW


def test_effective_speed_fallback():
    assert effective_speed_mps(None) == 11.0
    assert effective_speed_mps(0) == 11.0
    assert effective_speed_mps(20) == 20


def test_prefers_route_remaining_time():
    e = eta_from_remaining_distance(1000, 10, route_remaining_seconds=42, now=NOW)
    assert e.remaining_seconds == 42


def test_distance_over_speed_fallback():
    e = eta_from_remaining_distance(1000, 10, now=NOW)  # no route time
    assert e.remaining_seconds == 100


def test_confidence_reductions():
    assert score_confidence(speed_mps=None, data_age_seconds=0) == 0.8
    assert score_confidence(speed_mps=10, data_age_seconds=0, degraded=True) == 0.7
    assert score_confidence(speed_mps=10, data_age_seconds=100000) <= 0.6
    assert clamp01(1.5) == 1.0 and clamp01(-1) == 0.0
