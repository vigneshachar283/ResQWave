"""Pure geometry helpers."""

from __future__ import annotations

from app.routing.geometry import (
    distance_along_route_m,
    haversine_m,
    point_to_route_distance_m,
    route_length_m,
)

# straight ~ north-south line near Bangalore (lon,lat GeoJSON order)
LINE = {
    "type": "LineString",
    "coordinates": [[77.59, 12.97], [77.59, 12.98], [77.59, 12.99]],
}


def test_haversine_symmetric_and_zero():
    assert haversine_m((12.97, 77.59), (12.97, 77.59)) == 0.0
    a = (12.97, 77.59)
    b = (12.98, 77.59)
    assert abs(haversine_m(a, b) - haversine_m(b, a)) < 1e-6
    assert haversine_m(a, b) > 0


def test_route_length_positive():
    assert route_length_m(LINE) > 0


def test_distance_along_route_ordering():
    start = distance_along_route_m(LINE, (12.97, 77.59))
    mid = distance_along_route_m(LINE, (12.98, 77.59))
    end = distance_along_route_m(LINE, (12.99, 77.59))
    assert start <= mid <= end
    assert start == 0.0


def test_point_to_route_distance_on_route():
    assert point_to_route_distance_m(LINE, (12.98, 77.59)) < 1.0
    assert point_to_route_distance_m(LINE, (12.98, 78.5)) > 1000
