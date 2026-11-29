"""Hospital scoring (objective 3 + 6)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.hospitals.scoring import (
    HospitalCandidate,
    Weights,
    bed_fit,
    facility_match,
    freshness,
    passes_filters,
    rank,
    score,
    time_score,
)

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def make(**kw) -> HospitalCandidate:
    base = dict(
        id="h1",
        name="City Hospital",
        lat=12.97,
        lon=77.59,
        available_beds=5,
        total_beds=100,
        facilities=frozenset({"TRAUMA", "ICU"}),
        trauma_level=1,
        accepting=True,
        updated_at=NOW,
        eta_minutes=10.0,
    )
    base.update(kw)
    return HospitalCandidate(**base)


def test_time_score_monotonic():
    assert time_score(0) == 1.0
    assert time_score(None) == 0.0
    assert time_score(5) > time_score(50)


def test_bed_fit():
    assert bed_fit(make(available_beds=0)) == 0.0
    assert bed_fit(make(available_beds=1)) == 0.5
    assert bed_fit(make(available_beds=100)) == 1.0


def test_facility_match():
    c = make(facilities=frozenset({"TRAUMA", "ICU", "CATH_LAB"}))
    assert facility_match(c, set()) == 1.0
    assert facility_match(c, {"TRAUMA"}) == 1.0
    assert facility_match(c, {"TRAUMA", "BURN"}) == 0.5
    assert facility_match(c, {"BURN"}) == 0.0


def test_freshness_decay():
    assert freshness(make(updated_at=NOW), 300, NOW) == 1.0
    assert freshness(make(updated_at=NOW - timedelta(seconds=150)), 300, NOW) == 0.5
    assert freshness(make(updated_at=NOW - timedelta(seconds=600)), 300, NOW) == 0.0
    assert freshness(make(updated_at=None), 300, NOW) == 0.0


def test_filters_required_facility_and_beds_and_accepting():
    assert passes_filters(make(), {"TRAUMA"}, now=NOW) is True
    assert passes_filters(make(), {"TRAUMA", "BURN"}, now=NOW) is False  # missing facility
    assert passes_filters(make(available_beds=0), set(), now=NOW) is False  # no beds
    assert passes_filters(make(accepting=False), set(), now=NOW) is False  # not accepting


def test_rank_orders_best_first_and_filters():
    fast = make(id="fast", name="Fast", eta_minutes=3, available_beds=8, facilities=frozenset({"TRAUMA", "ICU"}))
    slow = make(id="slow", name="Slow", eta_minutes=40, available_beds=1, facilities=frozenset({"TRAUMA"}))
    no_facility = make(id="nofac", name="NoFac", eta_minutes=1, facilities=frozenset())
    out = rank([slow, no_facility, fast], {"TRAUMA"}, weights=Weights(), freshness_ttl_seconds=300, now=NOW)
    ids = [s.candidate.id for s in out]
    assert "nofac" not in ids  # filtered: missing required facility
    assert ids[0] == "fast"
    assert out[0].score >= out[-1].score
    assert set(out[0].breakdown) == {"time", "beds", "facility", "freshness"}


def test_score_breakdown_present():
    s = score(make(), {"TRAUMA"}, now=NOW)
    assert 0.0 < s.score <= 1.0
