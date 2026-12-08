"""OpenRouteService client: geocoding and heavy-goods-vehicle directions."""

from __future__ import annotations

import hashlib
import json
import logging
from collections import defaultdict
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from ..domain.route import METERS_PER_MILE, LatLon, Route, haversine_mi
from .errors import UpstreamError

log = logging.getLogger(__name__)

# Paths on HeiGIT's unified API host (settings.ORS_BASE_URL).
DIRECTIONS_PATH = "/openrouteservice/v2/directions/driving-hgv/geojson"
GEOCODE_PATH = "/pelias/v1/autocomplete"
ACCEPT = "application/json, application/geo+json"

ROUTE_CACHE_S = 15 * 60
GEOCODE_CACHE_S = 24 * 60 * 60
LB_PER_TONNE = 2204.62

# ORS rejects requests for alternative routes when the trip is longer than this
# (public API limit, in metres).
NATIVE_ALTERNATIVES_MAX_M = 100_000


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float

    @property
    def latlon(self) -> LatLon:
        return (self.lat, self.lon)


class OrsClient:
    def __init__(self, api_key: str | None = None, session: requests.Session | None = None):
        self.api_key = api_key if api_key is not None else settings.ORS_API_KEY
        self.base_url = settings.ORS_BASE_URL.rstrip("/")
        self.session = session or requests.Session()

    # -- geocoding -------------------------------------------------------

    def geocode(self, text: str, size: int = 5) -> list[Place]:
        key = _cache_key("geocode", text.strip().lower(), size)
        if (hit := cache.get(key)) is not None:
            return hit
        data = self._request(
            "GET",
            GEOCODE_PATH,
            params={"text": text, "size": size, "layers": "locality,address,venue,county,region"},
        )
        places = [
            Place(
                label=f["properties"].get("label", text),
                lon=f["geometry"]["coordinates"][0],
                lat=f["geometry"]["coordinates"][1],
            )
            for f in data.get("features", [])
        ]
        cache.set(key, places, GEOCODE_CACHE_S)
        return places

    # -- directions ------------------------------------------------------

    def directions(
        self,
        stops: list[LatLon],
        gross_weight_lb: float,
        alternatives: int = 0,
    ) -> list[Route]:
        """Truck routes through `stops` (origin, optional vias, destination)."""
        body: dict = {
            "coordinates": [[lon, lat] for lat, lon in stops],
            "instructions": True,
            "units": "m",
            # Snap each stop to the nearest road however far it is; synthetic via
            # points used for alternatives can land in a field.
            "radiuses": [-1] * len(stops),
            "options": {
                "vehicle_type": "hgv",
                "profile_params": {
                    "restrictions": {"weight": round(gross_weight_lb / LB_PER_TONNE, 1)}
                },
            },
        }
        if alternatives:
            body["alternative_routes"] = {
                "target_count": alternatives,
                "weight_factor": 1.6,
                "share_factor": 0.6,
            }

        key = _cache_key("directions", body)
        if (hit := cache.get(key)) is not None:
            return hit
        data = self._request("POST", DIRECTIONS_PATH, json=body)
        routes = [parse_feature(f) for f in data.get("features", [])]
        cache.set(key, routes, ROUTE_CACHE_S)
        return routes

    # -- transport -------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> dict:
        if not self.api_key:
            raise UpstreamError("Routing is not configured (missing ORS_API_KEY).", status=503)
        try:
            resp = self.session.request(
                method,
                self.base_url + path,
                # api.heigit.org negotiates strictly: the /geojson directions
                # endpoint answers 406 unless geo+json is acceptable.
                headers={"Authorization": self.api_key, "Accept": ACCEPT},
                timeout=settings.HTTP_TIMEOUT_S,
                **kwargs,
            )
        except requests.RequestException as exc:
            log.warning("ORS request failed: %s", exc)
            raise UpstreamError("The routing service could not be reached.") from exc

        if resp.status_code == 200:
            return resp.json()

        message = _ors_error_message(resp)
        log.warning("ORS %s %s -> %s: %s", method, path, resp.status_code, message)
        if resp.status_code == 429:
            raise UpstreamError("Routing rate limit reached. Try again in a minute.", status=429)
        if resp.status_code in (400, 404):
            raise UpstreamError(f"No truck route found: {message}", status=422)
        raise UpstreamError("The routing service returned an error.")


def parse_feature(feature: dict) -> Route:
    """Turn one ORS GeoJSON feature into a Route with per-vertex distance and time.

    ORS gives a duration per instruction step, where each step spans a range of
    geometry vertices. We spread each step's duration across its vertices in
    proportion to distance, so the time axis follows real road speeds.
    """
    coords = feature["geometry"]["coordinates"]
    points: list[LatLon] = [(c[1], c[0]) for c in coords]
    props = feature["properties"]

    leg_mi = [0.0] + [haversine_mi(points[i - 1], points[i]) for i in range(1, len(points))]
    cum_seconds = [0.0] * len(points)
    road_miles: dict[str, float] = defaultdict(float)

    steps = [step for seg in props.get("segments", []) for step in seg.get("steps", [])]
    for step in steps:
        start, end = step["way_points"]
        span = leg_mi[start + 1 : end + 1]
        span_total = sum(span)
        for offset, d in enumerate(span, start=start + 1):
            share = d / span_total if span_total > 0 else 1 / max(len(span), 1)
            cum_seconds[offset] = step["duration"] * share  # increment for now
        name = step.get("name") or ""
        if name and name != "-":
            road_miles[name] += step["distance"] / METERS_PER_MILE

    # Turn per-vertex increments into running totals.
    for i in range(1, len(cum_seconds)):
        cum_seconds[i] += cum_seconds[i - 1]

    cum_miles = [0.0] * len(points)
    for i in range(1, len(points)):
        cum_miles[i] = cum_miles[i - 1] + leg_mi[i]

    # Scale both axes so they agree exactly with the engine's own summary.
    summary = props.get("summary", {})
    if (dist_m := summary.get("distance")) and cum_miles[-1] > 0:
        factor = (dist_m / METERS_PER_MILE) / cum_miles[-1]
        cum_miles = [m * factor for m in cum_miles]
    if (dur := summary.get("duration")) and cum_seconds[-1] > 0:
        factor = dur / cum_seconds[-1]
        cum_seconds = [s * factor for s in cum_seconds]

    roads = [name for name, _ in sorted(road_miles.items(), key=lambda kv: -kv[1])]
    return Route(points=points, cum_miles=cum_miles, cum_seconds=cum_seconds, roads=roads)


def _ors_error_message(resp: requests.Response) -> str:
    try:
        err = resp.json().get("error")
    except ValueError:
        return resp.text[:200]
    if isinstance(err, dict):
        return str(err.get("message", err))
    return str(err)


def _cache_key(prefix: str, *parts) -> str:
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()
    return f"ors:{prefix}:{digest}"
