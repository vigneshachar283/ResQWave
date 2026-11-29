"""RoutingService: OSRM-first with haversine fallback (objective 2)."""

from __future__ import annotations

from app.config import settings
from app.routing.geometry import haversine_m
from app.routing.osrm import LatLon, OSRMClient, RouteResult, TableResult


def _straight_line_route(start: LatLon, end: LatLon, speed_mps: float) -> RouteResult:
    dist = haversine_m(start, end)
    speed = speed_mps if speed_mps > 0 else settings.fallback_speed_mps
    duration = dist / speed
    geometry = {
        "type": "LineString",
        "coordinates": [[start[1], start[0]], [end[1], end[0]]],
    }
    return RouteResult(distance_m=dist, duration_s=duration, geometry=geometry, legs=[], raw={"fallback": True})


class RoutingService:
    def __init__(self, client: OSRMClient | None = None) -> None:
        self.client = client or OSRMClient(settings.osrm_url, settings.osrm_profile)

    async def route(
        self, start: LatLon, end: LatLon, profile: str | None = None, speed_mps: float | None = None
    ) -> RouteResult:
        result = await self.client.route(start, end, profile=profile)
        if result is not None:
            return result
        return _straight_line_route(start, end, speed_mps or settings.fallback_speed_mps)

    async def table(self, sources: list[LatLon], destinations: list[LatLon]) -> TableResult | None:
        return await self.client.table(sources, destinations)

    def estimate_eta_seconds(self, remaining_distance_m: float, speed_mps: float | None = None) -> float:
        speed = speed_mps if (speed_mps and speed_mps > 0) else settings.fallback_speed_mps
        return remaining_distance_m / speed


routing_service = RoutingService()
