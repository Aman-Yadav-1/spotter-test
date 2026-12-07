"""Route geometry with a time axis, and checkpoint placement along it."""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass

EARTH_RADIUS_MI = 3958.7613
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_mi(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


@dataclass
class Route:
    """A drivable path where every vertex knows how far and how long from the start.

    `cum_miles` and `cum_seconds` are parallel to `points` and non-decreasing.
    Times come from the routing engine's own per-step durations, so ETAs reflect
    slow urban stretches and fast interstate stretches rather than an average speed.
    """

    points: list[LatLon]
    cum_miles: list[float]
    cum_seconds: list[float]
    roads: list[str]  # main roads, longest first, for a human-readable label

    @property
    def distance_mi(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_seconds[-1]

    def locate(self, mile: float) -> tuple[LatLon, float]:
        """Point and elapsed seconds at `mile` along the route (linear interpolation)."""
        mile = min(max(mile, 0.0), self.distance_mi)
        i = bisect.bisect_left(self.cum_miles, mile)
        if i == 0:
            return self.points[0], self.cum_seconds[0]
        if i >= len(self.points):
            return self.points[-1], self.cum_seconds[-1]
        m0, m1 = self.cum_miles[i - 1], self.cum_miles[i]
        t = 0.0 if m1 == m0 else (mile - m0) / (m1 - m0)
        (la0, lo0), (la1, lo1) = self.points[i - 1], self.points[i]
        point = (la0 + (la1 - la0) * t, lo0 + (lo1 - lo0) * t)
        secs = self.cum_seconds[i - 1] + (self.cum_seconds[i] - self.cum_seconds[i - 1]) * t
        return point, secs

    def simplified(self, step_mi: float = 0.5) -> list[tuple[float, float, float]]:
        """Thinned [lon, lat, seconds] triples for drawing and animating on the map."""
        out: list[tuple[float, float, float]] = []
        last_mile = -math.inf
        for (lat, lon), mile, secs in zip(self.points, self.cum_miles, self.cum_seconds):
            if mile - last_mile >= step_mi:
                out.append((round(lon, 5), round(lat, 5), round(secs)))
                last_mile = mile
        lat, lon = self.points[-1]
        end = (round(lon, 5), round(lat, 5), round(self.cum_seconds[-1]))
        if out[-1] != end:
            out.append(end)
        return out


def checkpoint_spacing_mi(distance_mi: float) -> int:
    """Sampling interval chosen from trip length (10 / 25 / 50 miles).

    Short trips get dense sampling so a local storm isn't skipped; long trips
    use wider spacing to keep the number of weather lookups bounded.
    """
    if distance_mi <= 150:
        return 10
    if distance_mi <= 600:
        return 25
    return 50


@dataclass(frozen=True)
class CheckpointPosition:
    mile: float
    point: LatLon
    elapsed_s: float
    covers_mi: float  # length of road this checkpoint stands for


def place_checkpoints(route: Route, spacing_mi: float) -> list[CheckpointPosition]:
    """Checkpoints at 0, N, 2N, … and at the destination.

    Each checkpoint represents the stretch of road within half an interval of it
    (clipped to the route), so the `covers_mi` values sum to the route length.
    """
    total = route.distance_mi
    miles = [i * spacing_mi for i in range(int(total // spacing_mi) + 1)]
    if total - miles[-1] > 1e-6:
        miles.append(total)

    positions = []
    for idx, mile in enumerate(miles):
        lo = (mile + miles[idx - 1]) / 2 if idx > 0 else 0.0
        hi = (mile + miles[idx + 1]) / 2 if idx < len(miles) - 1 else total
        point, elapsed = route.locate(mile)
        positions.append(CheckpointPosition(mile, point, elapsed, hi - lo))
    return positions
