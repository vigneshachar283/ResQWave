"""Thin async client for a self-hosted OSRM instance.

OSRM API docs: https://project-osrm.org/docs/v5.24.0/api/
Coordinates in URLs are `lon,lat`. We accept (lat, lon) tuples at our boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

LatLon = tuple[float, float]


@dataclass
class RouteResult:
    distance_m: float
    duration_s: float
    geometry: dict[str, Any]  # GeoJSON
    legs: list[dict[str, Any]]
    raw: dict[str, Any]


@dataclass
class TableResult:
    durations: list[list[float | None]]  # seconds; sources x destinations
    distances: list[list[float | None]]  # meters
    raw: dict[str, Any] = field(default_factory=dict)


class OSRMClient:
    def __init__(self, base_url: str, profile: str = "driving", timeout_s: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.profile = profile
        self.timeout_s = timeout_s

    def _coord(self, p: LatLon) -> str:
        return f"{p[1]},{p[0]}"  # lon,lat

    async def route(
        self, start: LatLon, end: LatLon, profile: str | None = None, alternatives: bool = False
    ) -> RouteResult | None:
        prof = profile or self.profile
        url = f"{self.base_url}/route/v1/{prof}/{self._coord(start)};{self._coord(end)}"
        params = {
            "overview": "full",
            "geometries": "geojson",
            "steps": "true",
            "alternatives": "true" if alternatives else "false",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
        except (httpx.HTTPError, ValueError):
            return None
        if data.get("code") != "Ok" or not data.get("routes"):
            return None
        r0 = data["routes"][0]
        return RouteResult(
            distance_m=float(r0.get("distance", 0.0)),
            duration_s=float(r0.get("duration", 0.0)),
            geometry=r0.get("geometry", {}),
            legs=r0.get("legs", []),
            raw=r0,
        )

    async def table(
        self, sources: list[LatLon], destinations: list[LatLon], profile: str | None = None
    ) -> TableResult | None:
        """Batch duration/distance matrix (used for hospital ranking)."""
        if not sources or not destinations:
            return None
        prof = profile or self.profile
        coords = sources + destinations
        coord_str = ";".join(self._coord(p) for p in coords)
        sources_idx = ",".join(str(i) for i in range(len(sources)))
        dest_idx = ",".join(str(len(sources) + i) for i in range(len(destinations)))
        url = f"{self.base_url}/table/v1/{prof}/{coord_str}"
        params = {"sources": sources_idx, "destinations": dest_idx}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
        except (httpx.HTTPError, ValueError):
            return None
        if data.get("code") != "Ok":
            return None
        return TableResult(
            durations=data.get("durations", []),
            distances=data.get("distances", []),
            raw=data,
        )
