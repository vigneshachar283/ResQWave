"""Pure hospital scoring. No DB, no network — fully unit-testable.

score = w_time*time_score + w_beds*bed_fit + w_fac*facility_match + w_fresh*freshness
Hard filters run first; a candidate that fails any filter is excluded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.events.schemas import utcnow


@dataclass(frozen=True)
class Weights:
    w_time: float = 0.5
    w_beds: float = 0.25
    w_fac: float = 0.25
    w_fresh: float = 0.1


@dataclass
class HospitalCandidate:
    id: str
    name: str
    lat: float
    lon: float
    available_beds: int
    total_beds: int
    facilities: frozenset[str]
    trauma_level: int | None = None
    accepting: bool = True
    updated_at: datetime | None = None
    eta_minutes: float | None = None  # road-network ETA from ambulance


@dataclass
class ScoredHospital:
    candidate: HospitalCandidate
    score: float
    breakdown: dict[str, float] = field(default_factory=dict)


def _norm_facilities(facilities: set[str] | frozenset[str] | list[str]) -> frozenset[str]:
    return frozenset(f.strip().upper() for f in facilities if f and f.strip())


def required_facilities_met(candidate: HospitalCandidate, required: set[str]) -> bool:
    return _norm_facilities(required).issubset(candidate.facilities)


def freshness(candidate: HospitalCandidate, ttl_seconds: int, now: datetime | None = None) -> float:
    """1.0 if just updated, decaying to 0.0 at ttl. Missing timestamp -> 0.0."""
    if candidate.updated_at is None:
        return 0.0
    now = now or utcnow()
    updated = candidate.updated_at
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    age = (now - updated).total_seconds()
    if age <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - age / ttl_seconds))


def facility_match(candidate: HospitalCandidate, required: set[str]) -> float:
    req = _norm_facilities(required)
    if not req:
        return 1.0
    return len(req & candidate.facilities) / len(req)


def bed_fit(candidate: HospitalCandidate, needed: int = 1, capacity_reference: int = 10) -> float:
    """Normalized bed availability. Must have >= `needed`; more headroom scores higher."""
    if candidate.available_beds < needed:
        return 0.0
    headroom = candidate.available_beds - needed
    return min(1.0, 0.5 + 0.5 * (headroom / capacity_reference))


def time_score(eta_minutes: float | None, scale_minutes: float = 30.0) -> float:
    """Map ETA to (0,1]; faster -> closer to 1. Unknown ETA -> 0."""
    if eta_minutes is None:
        return 0.0
    if eta_minutes <= 0:
        return 1.0
    return scale_minutes / (scale_minutes + eta_minutes)


def passes_filters(
    candidate: HospitalCandidate,
    required: set[str],
    *,
    min_beds: int = 1,
    freshness_ttl_seconds: int = 300,
    now: datetime | None = None,
    require_fresh: bool = False,
) -> bool:
    """Hard filters (objective 3)."""
    if not candidate.accepting:
        return False
    if candidate.available_beds < min_beds:
        return False
    if not required_facilities_met(candidate, required):
        return False
    if require_fresh and freshness(candidate, freshness_ttl_seconds, now) <= 0.0:
        return False
    return True


def score(
    candidate: HospitalCandidate,
    required: set[str],
    *,
    weights: Weights = Weights(),
    freshness_ttl_seconds: int = 300,
    now: datetime | None = None,
) -> ScoredHospital:
    ts = time_score(candidate.eta_minutes)
    bf = bed_fit(candidate)
    fm = facility_match(candidate, required)
    fr = freshness(candidate, freshness_ttl_seconds, now)
    raw = weights.w_time * ts + weights.w_beds * bf + weights.w_fac * fm + weights.w_fresh * fr
    weight_sum = weights.w_time + weights.w_beds + weights.w_fac + weights.w_fresh
    total = raw / weight_sum if weight_sum > 0 else 0.0  # normalize to [0,1]
    return ScoredHospital(
        candidate=candidate,
        score=round(total, 6),
        breakdown={"time": round(ts, 6), "beds": round(bf, 6), "facility": round(fm, 6), "freshness": round(fr, 6)},
    )


def rank(
    candidates: list[HospitalCandidate],
    required: set[str],
    *,
    weights: Weights = Weights(),
    freshness_ttl_seconds: int = 300,
    now: datetime | None = None,
    min_beds: int = 1,
    require_fresh: bool = False,
) -> list[ScoredHospital]:
    """Filter then score then sort best-first. Returns [] if nothing qualifies."""
    req = _norm_facilities(required)
    # normalize candidate facilities defensively
    for c in candidates:
        object.__setattr__(c, "facilities", _norm_facilities(set(c.facilities)))
    kept = [
        c
        for c in candidates
        if passes_filters(c, req, min_beds=min_beds, freshness_ttl_seconds=freshness_ttl_seconds, now=now, require_fresh=require_fresh)
    ]
    scored = [score(c, req, weights=weights, freshness_ttl_seconds=freshness_ttl_seconds, now=now) for c in kept]
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored
