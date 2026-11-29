"""Trip state machine + recalculation triggers (objectives 5, 6)."""

from __future__ import annotations

from app.trips.service import should_recalculate, should_switch_hospital
from app.trips.state import TripState, can_transition, coerce_state


def test_transitions():
    assert can_transition(TripState.CREATED, TripState.EN_ROUTE)
    assert can_transition(TripState.EN_ROUTE, TripState.REASSESSING)
    assert can_transition(TripState.REASSESSING, TripState.EN_ROUTE)
    assert can_transition(TripState.EN_ROUTE, TripState.ARRIVED)
    assert not can_transition(TripState.ARRIVED, TripState.EN_ROUTE)
    assert not can_transition(TripState.CREATED, TripState.ARRIVED)
    assert can_transition(TripState.EN_ROUTE, TripState.EN_ROUTE)  # self no-op


def test_coerce():
    assert coerce_state("EN_ROUTE") is TripState.EN_ROUTE
    assert coerce_state(TripState.ARRIVED) is TripState.ARRIVED


def test_recalc_triggers():
    base = dict(deviation_m=0.0, progress_deficit_m=0.0, eta_drift_s=0.0, deviation_threshold_m=50.0, eta_drift_threshold_s=60.0)
    assert should_recalculate(**base).recalc is False
    assert should_recalculate(**{**base, "deviation_m": 80}).reason == "route_deviation"
    assert should_recalculate(**{**base, "eta_drift_s": 120}).reason == "eta_drift"
    assert should_recalculate(**{**base, "destination_changed": True}).reason == "destination_changed"
    assert should_recalculate(**{**base, "signal_changed": True}).reason == "signal_changed"
    assert should_recalculate(**{**base, "manual": True}).reason == "manual"


def test_hospital_switch_hysteresis():
    assert should_switch_hospital(0.50, 0.56, margin=0.05) is True
    assert should_switch_hospital(0.50, 0.53, margin=0.05) is False
    assert should_switch_hospital(0.0, 0.10, margin=0.05) is True  # current unsuitable -> switch
