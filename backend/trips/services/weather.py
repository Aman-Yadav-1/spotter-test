"""Open-Meteo hourly forecast client.

Points are snapped to a 0.1° grid (~7 mi), which is finer than the forecast
models' own resolution, so nearby checkpoints share one lookup. Requests are
batched (Open-Meteo accepts many coordinates per call) and cached per batch.

Units are requested in Open-Meteo's metric defaults and converted here, so the
conversion is explicit and testable rather than hidden in query parameters.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from ..domain.risk import Conditions
from ..domain.route import LatLon
from .errors import UpstreamError

log = logging.getLogger(__name__)

GRID_DEG = 0.1
BATCH_SIZE = 100
CACHE_S = 30 * 60
MAX_FORECAST_DAYS = 16
HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")

KMH_TO_MPH = 1 / 1.609344
MM_TO_IN = 1 / 25.4
CM_TO_IN = 1 / 2.54


def snap(point: LatLon) -> LatLon:
    lat, lon = point
    return (round(round(lat / GRID_DEG) * GRID_DEG, 4), round(round(lon / GRID_DEG) * GRID_DEG, 4))


def floor_hour(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def forecast_horizon(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return floor_hour(now) + timedelta(days=MAX_FORECAST_DAYS - 1)


@dataclass(frozen=True)
class HourlySeries:
    """Forecast for one grid cell, one entry per UTC hour starting at `start`."""

    start: datetime
    hours: list[Conditions | None]

    def at(self, when: datetime) -> Conditions | None:
        """Conditions for the hour nearest `when`, or None outside the forecast."""
        offset = (when - self.start).total_seconds() / 3600
        idx = int(offset + 0.5)  # nearest hour; offset is never negative here
        if offset < -0.5 or idx >= len(self.hours):
            return None
        return self.hours[idx]


class WeatherClient:
    def __init__(self, session: requests.Session | None = None):
        self.url = settings.OPEN_METEO_URL
        self.session = session or requests.Session()

    def hourly(self, points: list[LatLon], start: datetime, end: datetime) -> dict[LatLon, HourlySeries]:
        """Hourly series for each point, keyed by the point's snapped grid cell.

        The window is clipped to what the forecast covers; anything outside it
        simply has no data (callers treat that as "unknown", never as "low risk").
        """
        start = floor_hour(start)
        end = min(floor_hour(end) + timedelta(hours=1), forecast_horizon())
        if end < start:
            return {}

        cells = sorted({snap(p) for p in points})
        result: dict[LatLon, HourlySeries] = {}
        for i in range(0, len(cells), BATCH_SIZE):
            result.update(self._batch(cells[i : i + BATCH_SIZE], start, end))
        return result

    def _batch(self, cells: list[LatLon], start: datetime, end: datetime) -> dict[LatLon, HourlySeries]:
        params = {
            "latitude": ",".join(f"{lat:.2f}" for lat, _ in cells),
            "longitude": ",".join(f"{lon:.2f}" for _, lon in cells),
            "hourly": ",".join(HOURLY_VARS),
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        }
        key = "wx:" + hashlib.sha256(repr(sorted(params.items())).encode()).hexdigest()
        if (hit := cache.get(key)) is not None:
            return hit

        try:
            resp = self.session.get(self.url, params=params, timeout=settings.HTTP_TIMEOUT_S)
        except requests.RequestException as exc:
            log.warning("Open-Meteo request failed: %s", exc)
            raise UpstreamError("The weather service could not be reached.") from exc
        if resp.status_code == 429:
            raise UpstreamError("Weather rate limit reached. Try again shortly.", status=429)
        if resp.status_code != 200:
            log.warning("Open-Meteo %s: %s", resp.status_code, resp.text[:300])
            raise UpstreamError("The weather service returned an error.")

        payload = resp.json()
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(cells):
            raise UpstreamError("The weather service returned an unexpected response.")

        series = {cell: parse_location(loc) for cell, loc in zip(cells, locations)}
        cache.set(key, series, CACHE_S)
        return series


def parse_location(loc: dict) -> HourlySeries:
    hourly = loc["hourly"]
    times = hourly["time"]
    start = datetime.fromtimestamp(times[0], tz=timezone.utc) if times else datetime.now(timezone.utc)

    def col(name: str) -> list:
        return hourly.get(name) or [None] * len(times)

    hours: list[Conditions | None] = []
    for wind, gust, rain, showers, snow in zip(
        col("wind_speed_10m"), col("wind_gusts_10m"), col("rain"), col("showers"), col("snowfall")
    ):
        if wind is None and rain is None and snow is None:
            hours.append(None)
            continue
        hours.append(
            Conditions(
                wind_mph=(wind or 0) * KMH_TO_MPH,
                gust_mph=gust * KMH_TO_MPH if gust is not None else None,
                # Hourly rain/showers/snowfall are totals for the preceding hour,
                # i.e. an hourly rate, which is what the risk table expects.
                rain_in_hr=((rain or 0) + (showers or 0)) * MM_TO_IN,
                snow_in_hr=(snow or 0) * CM_TO_IN,
            )
        )
    return HourlySeries(start=start, hours=hours)
