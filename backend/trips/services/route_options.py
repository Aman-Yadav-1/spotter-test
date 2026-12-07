"""Produce up to three genuinely different truck routes between two places.

OpenRouteService only returns native alternatives for trips under 100 km. For
longer trips we ask for the fastest route, then force detours through via points
offset to either side of the straight line between origin and destination, and
keep the results that differ meaningfully from what we already have.
"""

from __future__ import annotations

import logging
import math

from ..domain.route import LatLon, Route, haversine_mi
from .errors import UpstreamError
from .ors import NATIVE_ALTERNATIVES_MAX_M, OrsClient

log = logging.getLogger(__name__)

TARGET_ROUTES = 3
# Typical empty weight of a tractor + 53 ft trailer; ORS weight restrictions are
# about gross vehicle weight, while the driver enters cargo weight.
TARE_WEIGHT_LB = 35_000

# Via points as (fraction along the trip, sideways offset as a fraction of the
# crow-flies distance; positive = left of travel). Tried in order until we have
# enough distinct routes.
VIA_CANDIDATES = (
    (0.5, 0.18), (0.5, -0.18),
    (0.5, 0.32), (0.5, -0.32),
    (0.35, 0.22), (0.65, -0.22),
)
# Two routes that share more than this fraction of their road cells are the same option.
MAX_OVERLAP = 0.8
# Detours that take this much longer than the fastest route aren't worth offering.
MAX_DURATION_RATIO = 1.6
OVERLAP_CELL_DEG = 0.05


def build_route_options(client: OrsClient, origin: LatLon, destination: LatLon, cargo_lb: float) -> list[Route]:
    gross_lb = cargo_lb + TARE_WEIGHT_LB
    crow_mi = haversine_mi(origin, destination)
    if crow_mi < 0.5:
        raise UpstreamError("Origin and destination are the same place.", status=422)

    # Road distance is typically ~1.2–1.3x crow-flies; stay clear of ORS's limit.
    if crow_mi * 1.35 * 1609.344 < NATIVE_ALTERNATIVES_MAX_M:
        routes = client.directions([origin, destination], gross_lb, alternatives=TARGET_ROUTES)
    else:
        routes = client.directions([origin, destination], gross_lb)

    if not routes:
        raise UpstreamError("No truck route found between these places.", status=422)

    options = _distinct(routes)
    fastest_s = min(r.duration_s for r in options)

    for along, side in VIA_CANDIDATES:
        if len(options) >= TARGET_ROUTES:
            break
        via = _offset_point(origin, destination, along, side * crow_mi)
        try:
            candidate = client.directions([origin, via, destination], gross_lb)[0]
        except (UpstreamError, IndexError) as exc:
            log.info("Via-point alternative %s skipped: %s", via, exc)
            continue
        if candidate.duration_s > fastest_s * MAX_DURATION_RATIO:
            continue
        if _has_backtrack(candidate):
            continue
        if all(_overlap(candidate, existing) < MAX_OVERLAP for existing in options):
            options.append(candidate)

    return options[:TARGET_ROUTES]


def _distinct(routes: list[Route]) -> list[Route]:
    kept: list[Route] = []
    for route in routes:
        if all(_overlap(route, k) < MAX_OVERLAP for k in kept):
            kept.append(route)
    return kept


def _cells(route: Route) -> set[tuple[int, int]]:
    return {(int(lat // OVERLAP_CELL_DEG), int(lon // OVERLAP_CELL_DEG)) for lat, lon in route.points}


def _overlap(a: Route, b: Route) -> float:
    """Share of the shorter route's road cells that the other route also uses."""
    ca, cb = _cells(a), _cells(b)
    return len(ca & cb) / max(1, min(len(ca), len(cb)))


def _has_backtrack(route: Route) -> bool:
    """A via point snapped onto a dead-end road produces an out-and-back spur.

    Detect it by the route passing the same road cell twice, far apart in time.
    """
    seen: dict[tuple[int, int], float] = {}
    for (lat, lon), mile in zip(route.points, route.cum_miles):
        cell = (int(lat // OVERLAP_CELL_DEG), int(lon // OVERLAP_CELL_DEG))
        first = seen.setdefault(cell, mile)
        if mile - first > 15:
            return True
    return False


def _offset_point(a: LatLon, b: LatLon, along: float, offset_mi: float) -> LatLon:
    """Point `along` of the way from a to b, shifted `offset_mi` perpendicular to a→b.

    Uses a local equirectangular projection, accurate enough for picking a via point.
    """
    lat0 = math.radians((a[0] + b[0]) / 2)
    mi_per_deg_lat = 69.0
    mi_per_deg_lon = 69.0 * math.cos(lat0)
    dx = (b[1] - a[1]) * mi_per_deg_lon
    dy = (b[0] - a[0]) * mi_per_deg_lat
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length  # left-hand perpendicular unit vector
    x = a[1] * mi_per_deg_lon + dx * along + px * offset_mi
    y = a[0] * mi_per_deg_lat + dy * along + py * offset_mi
    return (y / mi_per_deg_lat, x / mi_per_deg_lon)
