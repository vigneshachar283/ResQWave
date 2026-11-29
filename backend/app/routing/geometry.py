"""Pure geometry helpers (WGS84). No external dependencies; unit-testable.

Distances are meters. Points are (lat, lon) tuples; GeoJSON line coords are [lon, lat].
"""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in meters between (lat, lon) points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def _geojson_line_coords(route_geojson: dict) -> list[tuple[float, float]]:
    """Extract [(lon, lat), ...] from a GeoJSON LineString (or Feature)."""
    if not route_geojson:
        return []
    geom = route_geojson.get("geometry", route_geojson)
    coords = geom.get("coordinates") or []
    return [(float(c[0]), float(c[1])) for c in coords if len(c) >= 2]


def _nearest_vertex_index(coords_lonlat: list[tuple[float, float]], point_latlon: tuple[float, float]) -> int:
    best_i = 0
    best_d = float("inf")
    for i, (lon, lat) in enumerate(coords_lonlat):
        d = haversine_m((lat, lon), point_latlon)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i


def distance_along_route_m(route_geojson: dict, point_latlon: tuple[float, float]) -> float:
    """Approx distance (m) from route start to the point's nearest vertex.

    Walks route vertices accumulating haversine distance up to the closest one.
    Good enough for ordering signals along a corridor; exact linear referencing
    would use PostGIS ST_LineLocatePoint. Point is (lat, lon).
    """
    coords = _geojson_line_coords(route_geojson)
    if len(coords) < 2:
        return 0.0
    idx = _nearest_vertex_index(coords, point_latlon)
    acc = 0.0
    for i in range(1, idx + 1):
        prev = (coords[i - 1][1], coords[i - 1][0])  # to (lat, lon)
        cur = (coords[i][1], coords[i][0])
        acc += haversine_m(prev, cur)
    return acc


def point_to_route_distance_m(route_geojson: dict, point_latlon: tuple[float, float]) -> float:
    """Approx distance (m) from a point to the route (min distance to any vertex)."""
    coords = _geojson_line_coords(route_geojson)
    if not coords:
        return float("inf")
    return min(haversine_m((lat, lon), point_latlon) for lon, lat in coords)


def route_length_m(route_geojson: dict) -> float:
    """Total route length in meters along its vertices."""
    coords = _geojson_line_coords(route_geojson)
    total = 0.0
    for i in range(1, len(coords)):
        total += haversine_m((coords[i - 1][1], coords[i - 1][0]), (coords[i][1], coords[i][0]))
    return total
