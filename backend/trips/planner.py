"""Trip planning: routes → checkpoints → weather at ETA → risk → recommendation.

This module is the only place that combines services with domain logic. It
returns plain dicts shaped for the API so views stay thin.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .domain.recommend import RouteScore, ScoredSegment, recommend, score_route
from .domain.risk import RiskLevel, assess
from .domain.route import Route, checkpoint_spacing_mi, place_checkpoints
from .services.ors import OrsClient, Place
from .services.providers import ors_client, using_mock_upstreams, weather_client
from .services.route_options import build_route_options
from .services.weather import WeatherClient, floor_hour, forecast_horizon, snap

ROUTE_LETTERS = "ABC"


@dataclass(frozen=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime
    load_lb: float


def plan_trip(req: TripRequest, ors: OrsClient | None = None, weather: WeatherClient | None = None) -> dict:
    ors = ors or ors_client()
    weather = weather or weather_client()

    routes = build_route_options(ors, req.origin.latlon, req.destination.latlon, req.load_lb)
    routes.sort(key=lambda r: r.duration_s)  # Route A is always the fastest

    # One spacing for every option so their mileage totals are comparable.
    spacing = checkpoint_spacing_mi(routes[0].distance_mi)
    placements = {i: place_checkpoints(r, spacing) for i, r in enumerate(routes)}

    latest_arrival = req.departure + timedelta(seconds=max(r.duration_s for r in routes))
    all_points = [cp.point for cps in placements.values() for cp in cps]
    forecasts = weather.hourly(all_points, req.departure, latest_arrival)

    route_payloads: list[dict] = []
    scores: list[RouteScore] = []
    for i, route in enumerate(routes):
        route_id = ROUTE_LETTERS[i]
        checkpoints, segments = [], []
        for cp in placements[i]:
            eta = req.departure + timedelta(seconds=cp.elapsed_s)
            series = forecasts.get(snap(cp.point))
            conditions = series.at(eta) if series else None
            assessment = assess(conditions, req.load_lb) if conditions else None
            level = assessment.level if assessment else None
            segments.append(ScoredSegment(level, cp.covers_mi))
            checkpoints.append(
                {
                    "mile": round(cp.mile, 1),
                    "lat": round(cp.point[0], 5),
                    "lon": round(cp.point[1], 5),
                    "eta": eta.isoformat(),
                    "covers_mi": round(cp.covers_mi, 2),
                    "risk": level.slug if level is not None else None,
                    "reasons": assessment.reasons if assessment else [],
                    "factors": {k: v.slug for k, v in assessment.factors.items()} if assessment else None,
                    "weather": _weather_dict(conditions),
                }
            )
        score = score_route(route_id, segments, route.duration_s)
        scores.append(score)
        route_payloads.append(_route_dict(route_id, route, req.departure, checkpoints, score))

    rec = recommend(scores)
    rank = {s.route_id: n + 1 for n, s in enumerate(rec.ranking)}
    for payload in route_payloads:
        payload["rank"] = rank[payload["id"]]

    return {
        "origin": _place_dict(req.origin),
        "destination": _place_dict(req.destination),
        "departure": req.departure.isoformat(),
        "load_lb": req.load_lb,
        "spacing_mi": spacing,
        "forecast_until": forecast_horizon().isoformat(),
        "recommended_route_id": rec.best.route_id,
        "recommendation_reason": rec.reason,
        "routes": route_payloads,
        "bounds": _bounds(routes),
        "demo_data": using_mock_upstreams(),
    }


def _route_dict(route_id: str, route: Route, departure: datetime, checkpoints: list[dict], score: RouteScore) -> dict:
    known = [cp["risk"] for cp in checkpoints if cp["risk"]]
    worst = max((RiskLevel[r.upper()] for r in known), default=None)
    return {
        "id": route_id,
        "name": f"Route {route_id}",
        "via": route.roads[:2],
        "distance_mi": round(route.distance_mi, 1),
        "duration_s": round(route.duration_s),
        "arrival": (departure + timedelta(seconds=route.duration_s)).isoformat(),
        "summary": {
            "miles_by_risk": {lvl.slug: round(mi, 1) for lvl, mi in score.miles_by_level.items()},
            "unknown_mi": round(score.unknown_miles, 1),
            "average_risk": round(score.average_risk, 2) if score.average_risk is not None else None,
            "worst_risk": worst.slug if worst is not None else None,
        },
        "geometry": route.simplified(),
        "checkpoints": checkpoints,
    }


def _weather_dict(c) -> dict | None:
    if c is None:
        return None
    return {
        "wind_mph": round(c.wind_mph, 1),
        "gust_mph": round(c.gust_mph, 1) if c.gust_mph is not None else None,
        "rain_in_hr": round(c.rain_in_hr, 2),
        "snow_in_hr": round(c.snow_in_hr, 1),
    }


def _place_dict(p: Place) -> dict:
    return {"label": p.label, "lat": p.lat, "lon": p.lon}


def _bounds(routes: list[Route]) -> list[float]:
    lats = [lat for r in routes for lat, _ in r.points]
    lons = [lon for r in routes for _, lon in r.points]
    return [min(lons), min(lats), max(lons), max(lats)]


# -- corridor heatmap ------------------------------------------------------

HEATMAP_HOURS = 48
HEATMAP_CELLS_LONG_AXIS = 16
MIN_STEP_DEG = 0.1


def corridor_heatmap(
    bounds: list[float], start: datetime, load_lb: float, weather: WeatherClient | None = None
) -> dict:
    """Risk level on a grid covering the trip corridor, for every hour 0–48.

    All 49 frames come back in one response so the time slider only swaps
    which frame is drawn; scrubbing never waits on the network.
    """
    weather = weather or weather_client()
    min_lon, min_lat, max_lon, max_lat = bounds
    pad_lat = max((max_lat - min_lat) * 0.12, 0.3)
    pad_lon = max((max_lon - min_lon) * 0.12, 0.3)
    min_lat, max_lat = min_lat - pad_lat, max_lat + pad_lat
    min_lon, max_lon = min_lon - pad_lon, max_lon + pad_lon

    # Roughly square cells in miles: longitude degrees shrink with latitude.
    cos_lat = math.cos(math.radians((min_lat + max_lat) / 2))
    span = max(max_lat - min_lat, (max_lon - min_lon) * cos_lat)
    step_lat = max(span / (HEATMAP_CELLS_LONG_AXIS - 1), MIN_STEP_DEG)
    step_lon = max(step_lat / max(cos_lat, 0.2), MIN_STEP_DEG)

    n_lat = int((max_lat - min_lat) / step_lat) + 1
    n_lon = int((max_lon - min_lon) / step_lon) + 1
    points = [
        (min_lat + r * step_lat, min_lon + c * step_lon) for r in range(n_lat) for c in range(n_lon)
    ]

    start = floor_hour(start)
    end = start + timedelta(hours=HEATMAP_HOURS)
    forecasts = weather.hourly(points, start, end)

    frames: list[list[int]] = []
    for h in range(HEATMAP_HOURS + 1):
        when = start + timedelta(hours=h)
        frame = []
        for p in points:
            series = forecasts.get(snap(p))
            cond = series.at(when) if series else None
            frame.append(int(assess(cond, load_lb).level) if cond else -1)
        frames.append(frame)

    return {
        "start": start.isoformat(),
        "step_hours": 1,
        "cell_deg": [round(step_lat, 4), round(step_lon, 4)],
        "points": [[round(lon, 4), round(lat, 4)] for lat, lon in points],
        "frames": frames,
        "demo_data": using_mock_upstreams(),
    }


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
