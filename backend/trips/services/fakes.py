"""Deterministic stand-ins for OpenRouteService and Open-Meteo.

Used by the test suite, and by local development when MOCK_UPSTREAMS=1 so the
whole app can run offline without an API key. Never enabled in production.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from ..domain.risk import Conditions
from ..domain.route import LatLon, Route, haversine_mi
from .ors import Place
from .weather import HourlySeries, floor_hour, forecast_horizon, snap

FAKE_PLACES = [
    Place("Denver, CO, USA", 39.7392, -104.9903),
    Place("Chicago, IL, USA", 41.8781, -87.6298),
    Place("Kansas City, MO, USA", 39.0997, -94.5786),
    Place("Omaha, NE, USA", 41.2565, -95.9345),
    Place("Dallas, TX, USA", 32.7767, -96.7970),
    Place("Salt Lake City, UT, USA", 40.7608, -111.8910),
]


class FakeOrsClient:
    """Three smooth arcs between the stops, bowed by different amounts."""

    SPEED_MPH = 58
    BOWS = (0.0, 0.12, -0.15)
    ROADS = (["I-80", "I-76"], ["US-34", "I-80"], ["I-70", "US-36"])

    def geocode(self, text: str, size: int = 5) -> list[Place]:
        q = text.lower()
        return [p for p in FAKE_PLACES if q[:3] in p.label.lower()][:size]

    def directions(self, stops: list[LatLon], gross_weight_lb: float, alternatives: int = 0) -> list[Route]:
        if len(stops) > 2:
            return []  # the fake already returns three distinct arcs for any trip
        origin, destination = stops
        return [self._arc(origin, destination, bow, roads) for bow, roads in zip(self.BOWS, self.ROADS)]

    def _arc(self, a: LatLon, b: LatLon, bow: float, roads: list[str]) -> Route:
        n = 400
        dlat, dlon = b[0] - a[0], b[1] - a[1]
        points = []
        for i in range(n + 1):
            t = i / n
            bulge = math.sin(math.pi * t) * bow
            points.append((a[0] + dlat * t + dlon * bulge, a[1] + dlon * t - dlat * bulge))
        cum = [0.0]
        for i in range(1, len(points)):
            cum.append(cum[-1] + haversine_mi(points[i - 1], points[i]))
        # Slower average on the bowed routes, to make the trade-off visible.
        speed = self.SPEED_MPH * (1 - abs(bow) * 0.4)
        secs = [m / speed * 3600 for m in cum]
        return Route(points=points, cum_miles=cum, cum_seconds=secs, roads=roads)


class FakeWeatherClient:
    """A storm cell that drifts east-north-east across the central US.

    Intensity falls off with distance from the storm centre, so every risk band
    appears somewhere, and the field changes hour to hour.
    """

    def __init__(self, origin_time: datetime | None = None):
        self.t0 = floor_hour(origin_time or datetime.now(timezone.utc))

    def hourly(self, points: list[LatLon], start: datetime, end: datetime) -> dict[LatLon, HourlySeries]:
        start = floor_hour(start)
        end = min(floor_hour(end) + timedelta(hours=1), forecast_horizon())
        hours = int((end - start).total_seconds() // 3600) + 1
        out = {}
        for cell in {snap(p) for p in points}:
            out[cell] = HourlySeries(
                start=start,
                hours=[self.conditions(cell, start + timedelta(hours=h)) for h in range(hours)],
            )
        return out

    def conditions(self, point: LatLon, when: datetime) -> Conditions:
        hours = (when - self.t0).total_seconds() / 3600
        centre = (39.5 + 0.03 * hours, -101.0 + 0.22 * hours)
        dist = haversine_mi(point, centre)
        core = math.exp(-((dist / 160) ** 2))
        wind = 12 + 48 * core
        cold = point[0] > 40.2  # north of the line, precipitation falls as snow
        return Conditions(
            wind_mph=wind,
            gust_mph=wind * 1.35,
            rain_in_hr=0 if cold else 0.9 * core,
            snow_in_hr=2.8 * core if cold else 0,
        )
