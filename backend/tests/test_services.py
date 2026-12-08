import json
from datetime import datetime, timedelta, timezone

import pytest
import requests

from trips.domain.route import Route
from trips.services.ors import OrsClient, parse_feature
from trips.services.route_options import _has_backtrack, _remove_spurs, build_route_options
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


def densify(points, step_deg=0.002):
    """Interpolate so consecutive vertices are ~0.15 mi apart, like real ORS geometry."""
    out = [points[0]]
    for (la0, lo0), (la1, lo1) in zip(points, points[1:]):
        n = max(1, round(max(abs(la1 - la0), abs(lo1 - lo0)) / step_deg))
        out += [(la0 + (la1 - la0) * k / n, lo0 + (lo1 - lo0) * k / n) for k in range(1, n + 1)]
    return out


class TestRemoveSpurs:
    # East along 40°N, with a 20 mi side trip north at -99.5 and straight back.
    MAIN = [(40.0, -101.0), (40.0, -99.5)]
    SPUR = [(40.29, -99.5), (40.0, -99.5)]
    REST = [(40.0, -98.0)]

    def test_out_and_back_detour_is_cut(self):
        straight = line_route(densify(self.MAIN + self.REST))
        detour = line_route(densify(self.MAIN + self.SPUR + self.REST))
        assert _has_backtrack(detour)
        cleaned = _remove_spurs(detour)
        assert not _has_backtrack(cleaned)
        assert cleaned.distance_mi == pytest.approx(straight.distance_mi, abs=0.5)
        assert cleaned.duration_s == pytest.approx(straight.duration_s, abs=60)
        assert max(lat for lat, _ in cleaned.points) < 40.01
        assert all(b >= a for a, b in zip(cleaned.cum_miles, cleaned.cum_miles[1:]))
        assert all(b >= a for a, b in zip(cleaned.cum_seconds, cleaned.cum_seconds[1:]))

    def test_return_on_opposite_carriageway_counts_as_same_road(self):
        back = [(40.29, -99.499), (40.0, -99.499)]  # ~0.05 mi east of the way out
        detour = line_route(densify(self.MAIN + [self.SPUR[0]] + back + self.REST))
        assert _remove_spurs(detour).distance_mi < detour.distance_mi - 35

    def test_route_without_detour_is_unchanged(self):
        route = line_route(densify(self.MAIN + self.REST))
        assert _remove_spurs(route) is route

    def test_short_loops_are_kept(self):
        # Under MIN_SPUR_MI (e.g. an interchange or a block around a depot): leave it.
        loop = [(40.0, -99.5), (40.05, -99.5), (40.0, -99.5)]
        route = line_route(densify(self.MAIN + loop[1:] + self.REST))
        assert _remove_spurs(route) is route


class RecordingSession:
    """Captures the outgoing request instead of hitting the network."""

    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        resp = requests.Response()
        resp.status_code = 200
        resp._content = json.dumps(self.payload).encode()
        return resp


class TestOrsClientRequests:
    def test_directions_accepts_geojson(self):
        # api.heigit.org answers 406 on /geojson unless geo+json is acceptable.
        session = RecordingSession({"features": [ors_feature()]})
        OrsClient(api_key="k", session=session).directions([(40.0, -100.0), (40.3, -100.0)], 77_000)
        method, url, kwargs = session.calls[0]
        assert url.endswith("/openrouteservice/v2/directions/driving-hgv/geojson")
        assert "application/geo+json" in kwargs["headers"]["Accept"]
        assert kwargs["headers"]["Authorization"] == "k"

    def test_geocode_parses_pelias_features(self):
        payload = {"features": [{"geometry": {"coordinates": [-104.98, 39.74]}, "properties": {"label": "Denver, CO, USA"}}]}
        session = RecordingSession(payload)
        places = OrsClient(api_key="k", session=session).geocode("Denver-test-unique")
        assert places[0].label == "Denver, CO, USA"
        assert (places[0].lat, places[0].lon) == (39.74, -104.98)
        assert session.calls[0][1].endswith("/pelias/v1/autocomplete")
