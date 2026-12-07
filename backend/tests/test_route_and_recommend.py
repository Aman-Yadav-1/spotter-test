import pytest

from trips.domain.recommend import ScoredSegment, recommend, score_route
from trips.domain.risk import RiskLevel as R
from trips.domain.route import Route, checkpoint_spacing_mi, place_checkpoints


def straight_route(miles: float, mph: float = 60) -> Route:
    """A due-north route with vertices every mile, at constant speed."""
    n = int(miles)
    cum = [float(i) for i in range(n + 1)]
    if cum[-1] < miles:
        cum.append(miles)
    # ~69 miles per degree of latitude
    points = [(40 + m / 69.0, -100.0) for m in cum]
    seconds = [m / mph * 3600 for m in cum]
    return Route(points=points, cum_miles=cum, cum_seconds=seconds, roads=["I-00"])


class TestSpacing:
    @pytest.mark.parametrize("miles, spacing", [(40, 10), (150, 10), (151, 25), (600, 25), (601, 50)])
    def test_auto_spacing(self, miles, spacing):
        assert checkpoint_spacing_mi(miles) == spacing


class TestPlaceCheckpoints:
    def test_includes_origin_every_interval_and_destination(self):
        cps = place_checkpoints(straight_route(55), 10)
        assert [round(c.mile) for c in cps] == [0, 10, 20, 30, 40, 50, 55]

    def test_coverage_sums_to_route_length(self):
        route = straight_route(137.5)
        cps = place_checkpoints(route, 25)
        assert sum(c.covers_mi for c in cps) == pytest.approx(route.distance_mi)

    def test_eta_follows_route_timeline(self):
        cps = place_checkpoints(straight_route(120, mph=60), 25)
        # 50 miles at 60 mph = 50 minutes
        assert cps[2].elapsed_s == pytest.approx(50 * 60)

    def test_no_duplicate_destination_when_length_is_a_multiple(self):
        cps = place_checkpoints(straight_route(50), 10)
        assert [c.mile for c in cps][-2:] == [40, 50]


def seg(level, miles=10):
    return ScoredSegment(level, miles)


class TestScoring:
    def test_average_is_mile_weighted_and_skips_unknown(self):
        score = score_route("a", [seg(R.LOW, 30), seg(R.HIGH, 10), seg(None, 50)], 3600)
        assert score.average_risk == pytest.approx(0.5)
        assert score.unknown_miles == 50


class TestRecommend:
    def test_fewest_severe_miles_beats_faster_route(self):
        safe = score_route("safe", [seg(R.HIGH, 40)], duration_s=10_000)
        fast = score_route("fast", [seg(R.SEVERE, 5), seg(R.LOW, 35)], duration_s=5_000)
        rec = recommend([fast, safe])
        assert rec.best.route_id == "safe"
        assert "Severe" in rec.reason

    def test_no_travel_is_worse_than_severe(self):
        a = score_route("a", [seg(R.NO_TRAVEL, 1), seg(R.LOW, 39)], 1000)
        b = score_route("b", [seg(R.SEVERE, 30), seg(R.LOW, 10)], 2000)
        assert recommend([a, b]).best.route_id == "b"

    def test_high_miles_break_severe_tie(self):
        a = score_route("a", [seg(R.HIGH, 20)], 1000)
        b = score_route("b", [seg(R.HIGH, 10), seg(R.MODERATE, 10)], 2000)
        assert recommend([a, b]).best.route_id == "b"

    def test_average_risk_breaks_high_tie(self):
        a = score_route("a", [seg(R.MODERATE, 20)], 1000)
        b = score_route("b", [seg(R.MODERATE, 5), seg(R.LOW, 15)], 2000)
        assert recommend([a, b]).best.route_id == "b"

    def test_duration_is_last_resort(self):
        a = score_route("a", [seg(R.LOW, 20)], 2000)
        b = score_route("b", [seg(R.LOW, 20)], 1000)
        rec = recommend([a, b])
        assert rec.best.route_id == "b"
        assert "travel time" in rec.reason

    def test_float_noise_does_not_decide(self):
        a = score_route("a", [seg(R.HIGH, 10.00001)], 1000)
        b = score_route("b", [seg(R.HIGH, 10.0)], 2000)
        assert recommend([a, b]).best.route_id == "a"
