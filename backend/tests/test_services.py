from datetime import datetime, timedelta, timezone

import pytest

from trips.domain.route import Route
from trips.services.ors import parse_feature
from trips.services.route_options import build_route_options
from trips.services.weather import HourlySeries, parse_location, snap


def ors_feature():
    """Shape of an ORS /directions geojson feature: 3 vertices, 2 steps."""
    return {
        "geometry": {"coordinates": [[-100.0, 40.0], [-100.0, 40.1], [-100.0, 40.3]]},
        "properties": {
            "summary": {"distance": 34_000.0, "duration": 1500.0},
            "segments": [
                {
                    "steps": [
                        {"distance": 11_000, "duration": 900, "name": "Main St", "way_points": [0, 1]},
                        {"distance": 23_000, "duration": 600, "name": "I-80", "way_points": [1, 2]},
                        {"distance": 0, "duration": 0, "name": "-", "way_points": [2, 2]},
                    ]
                }
            ],
        },
    }


class TestParseOrsFeature:
    def test_time_axis_follows_step_durations(self):
        route = parse_feature(ors_feature())
        # Slow first step (900 s) then fast second step (600 s), not a flat average.
        assert route.cum_seconds == pytest.approx([0, 900, 1500])

    def test_distance_matches_engine_summary(self):
        route = parse_feature(ors_feature())
        assert route.distance_mi == pytest.approx(34_000 / 1609.344)

    def test_roads_ranked_by_distance(self):
        assert parse_feature(ors_feature()).roads == ["I-80", "Main St"]


class TestParseOpenMeteo:
    def test_units_are_converted_and_rain_includes_showers(self):
        t0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
        series = parse_location(
            {
                "hourly": {
                    "time": [t0, t0 + 3600],
                    "wind_speed_10m": [80.4672, None],  # km/h → 50 mph
                    "wind_gusts_10m": [100.0, None],
                    "rain": [2.54, None],  # mm → 0.1 in
                    "showers": [2.54, None],
                    "snowfall": [2.54, None],  # cm → 1 in
                }
            }
        )
        c = series.hours[0]
        assert c.wind_mph == pytest.approx(50)
        assert c.rain_in_hr == pytest.approx(0.2)
        assert c.snow_in_hr == pytest.approx(1.0)
        assert series.hours[1] is None

    def test_lookup_uses_nearest_hour_and_none_outside_range(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        series = HourlySeries(start=start, hours=["h0", "h1"])  # type: ignore[list-item]
        assert series.at(start + timedelta(minutes=29)) == "h0"
        assert series.at(start + timedelta(minutes=31)) == "h1"
        assert series.at(start + timedelta(hours=3)) is None

    def test_snap_groups_nearby_points(self):
        assert snap((40.01, -100.04)) == snap((39.97, -99.96)) == (40.0, -100.0)


def line_route(points, mph=60):
    from trips.domain.route import haversine_mi

    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + haversine_mi(a, b))
    return Route(points=points, cum_miles=cum, cum_seconds=[m / mph * 3600 for m in cum], roads=[])


class StubOrs:
    """Long trip: no native alternatives, via-point requests return detours."""

    def __init__(self):
        self.calls = []

    def directions(self, stops, gross_weight_lb, alternatives=0):
        self.calls.append((stops, gross_weight_lb, alternatives))
        a, b = stops[0], stops[-1]
        if len(stops) == 2:
            return [line_route([a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b])]
        via = stops[1]
        return [line_route([a, via, b])]


class TestRouteOptions:
    def test_long_trip_gets_three_distinct_routes_via_detours(self):
        ors = StubOrs()
        routes = build_route_options(ors, (39.7, -105.0), (41.9, -87.6), cargo_lb=20_000)
        assert len(routes) == 3
        assert ors.calls[0][2] == 0  # did not ask ORS for native alternatives
        # Gross weight passed to the truck profile includes the rig's tare weight.
        assert ors.calls[0][1] == 55_000

    def test_short_trip_asks_for_native_alternatives(self):
        ors = StubOrs()
        build_route_options(ors, (39.70, -105.0), (39.90, -104.8), cargo_lb=20_000)
        assert ors.calls[0][2] == 3
