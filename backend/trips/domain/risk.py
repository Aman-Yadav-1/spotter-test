"""Weather risk classification for a single checkpoint.

Pure functions only: no Django, no I/O. Thresholds come straight from the
spec table; boundary handling is documented next to each band so the
behaviour at exact values (e.g. rain = 0.25 in/hr) is never ambiguous.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def slug(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True)
class Band:
    """`value >= threshold` (or `>` when `strict`) means at least `level`."""

    threshold: float
    level: RiskLevel
    strict: bool = False

    def matches(self, value: float) -> bool:
        return value > self.threshold if self.strict else value >= self.threshold


# Bands are ordered most severe first; the first match wins.
#
# Wind:  <25 | 25–34 | 35–44 | 45–54 | >=55 mph. Lower bounds inclusive.
WIND_BANDS = (
    Band(55, RiskLevel.NO_TRAVEL),
    Band(45, RiskLevel.SEVERE),
    Band(35, RiskLevel.HIGH),
    Band(25, RiskLevel.MODERATE),
)
# Rain:  <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 in/hr.
# Shared edges (0.25, 0.50) go to the more severe band; 1.00 exactly is
# Severe because No Travel is defined as strictly greater than 1.00.
RAIN_BANDS = (
    Band(1.00, RiskLevel.NO_TRAVEL, strict=True),
    Band(0.50, RiskLevel.SEVERE),
    Band(0.25, RiskLevel.HIGH),
    Band(0.10, RiskLevel.MODERATE),
)
# Snow:  <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 in/hr. Same edge rules as rain.
SNOW_BANDS = (
    Band(3.0, RiskLevel.NO_TRAVEL, strict=True),
    Band(2.0, RiskLevel.SEVERE),
    Band(1.0, RiskLevel.HIGH),
    Band(0.5, RiskLevel.MODERATE),
)

# Load rules (applied to wind only, and only ever raise the level).
HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # 45–54 mph + load > 30,000 lb -> No Travel
HEAVY_LOAD_SEVERE_LB = 40_000  # 35–44 mph + load > 40,000 lb -> Severe


@dataclass(frozen=True)
class Conditions:
    """Hourly weather at one place and time, in US units."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None  # informational only, not used for risk


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    factors: dict[str, RiskLevel]
    reasons: list[str] = field(default_factory=list)


def classify(value: float, bands: tuple[Band, ...]) -> RiskLevel:
    for band in bands:
        if band.matches(value):
            return band.level
    return RiskLevel.LOW


def wind_level(wind_mph: float, load_lb: float) -> tuple[RiskLevel, str | None]:
    """Wind level after load rules, plus a reason when a load rule fired."""
    base = classify(wind_mph, WIND_BANDS)
    if base == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return RiskLevel.NO_TRAVEL, (
            f"45–54 mph wind with a load over {HEAVY_LOAD_NO_TRAVEL_LB:,} lb"
        )
    if base == RiskLevel.HIGH and load_lb > HEAVY_LOAD_SEVERE_LB:
        return RiskLevel.SEVERE, (
            f"35–44 mph wind with a load over {HEAVY_LOAD_SEVERE_LB:,} lb"
        )
    return base, None


def assess(conditions: Conditions, load_lb: float) -> Assessment:
    """Overall checkpoint risk = the worst of wind (load-adjusted), rain, snow."""
    wind, load_reason = wind_level(conditions.wind_mph, load_lb)
    factors = {
        "wind": wind,
        "rain": classify(conditions.rain_in_hr, RAIN_BANDS),
        "snow": classify(conditions.snow_in_hr, SNOW_BANDS),
    }
    level = max(factors.values())

    # Name what drives the level; the measured values are reported separately.
    reasons: list[str] = []
    if level > RiskLevel.LOW:
        if factors["wind"] == level:
            reasons.append(load_reason or "Wind")
        if factors["rain"] == level:
            reasons.append("Rain")
        if factors["snow"] == level:
            reasons.append("Snow")

    return Assessment(level=level, factors=factors, reasons=reasons)
