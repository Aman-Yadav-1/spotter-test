"""Route scoring and recommendation.

Ranking is strictly lexicographic, in the order the spec prescribes, with one
addition: No Travel miles are compared first. The spec lists "fewest Severe
miles" as the top criterion but No Travel is worse than Severe, so a route that
crosses a No Travel stretch must never beat one that doesn't.
"""

from __future__ import annotations

from dataclasses import dataclass

from .risk import RiskLevel

# Mileage is compared at 0.1 mi resolution so float noise never decides a tie.
_MILE_PRECISION = 1
_AVG_PRECISION = 3


@dataclass(frozen=True)
class ScoredSegment:
    level: RiskLevel | None  # None = no forecast available for that time
    miles: float


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float | None  # mile-weighted, over segments with a forecast
    duration_s: float

    @property
    def sort_key(self) -> tuple:
        m = self.miles_by_level
        avg = self.average_risk if self.average_risk is not None else float("inf")
        return (
            round(m[RiskLevel.NO_TRAVEL], _MILE_PRECISION),
            round(m[RiskLevel.SEVERE], _MILE_PRECISION),
            round(m[RiskLevel.HIGH], _MILE_PRECISION),
            round(avg, _AVG_PRECISION),
            self.duration_s,
        )


def score_route(route_id: str, segments: list[ScoredSegment], duration_s: float) -> RouteScore:
    miles_by_level = {level: 0.0 for level in RiskLevel}
    unknown = 0.0
    weighted = 0.0
    for seg in segments:
        if seg.level is None:
            unknown += seg.miles
            continue
        miles_by_level[seg.level] += seg.miles
        weighted += int(seg.level) * seg.miles

    known = sum(miles_by_level.values())
    average = weighted / known if known > 0 else None
    return RouteScore(route_id, miles_by_level, unknown, average, duration_s)


@dataclass(frozen=True)
class Recommendation:
    ranking: list[RouteScore]  # best first
    reason: str

    @property
    def best(self) -> RouteScore:
        return self.ranking[0]


_CRITERIA = (
    "fewer No Travel miles",
    "fewer Severe miles",
    "fewer High-risk miles",
    "lower average risk",
    "shorter travel time",
)


def recommend(scores: list[RouteScore]) -> Recommendation:
    if not scores:
        raise ValueError("No routes to compare")
    ranking = sorted(scores, key=lambda s: s.sort_key)
    if len(ranking) == 1:
        return Recommendation(ranking, "Only one route was available.")

    best, runner_up = ranking[0], ranking[1]
    reason = "All routes score identically; picked the first."
    for name, a, b in zip(_CRITERIA, best.sort_key, runner_up.sort_key):
        if a != b:
            reason = f"Recommended for {name} than the next-best option."
            break
    return Recommendation(ranking, reason)
