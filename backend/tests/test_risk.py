import pytest

from trips.domain.risk import (
    RAIN_BANDS,
    SNOW_BANDS,
    WIND_BANDS,
    Conditions,
    RiskLevel as R,
    assess,
    classify,
    wind_level,
)

LIGHT = 10_000


@pytest.mark.parametrize(
    "mph, expected",
    [(0, R.LOW), (24.9, R.LOW), (25, R.MODERATE), (34.9, R.MODERATE), (35, R.HIGH),
     (44.9, R.HIGH), (45, R.SEVERE), (54.9, R.SEVERE), (55, R.NO_TRAVEL), (80, R.NO_TRAVEL)],
)
def test_wind_bands(mph, expected):
    assert classify(mph, WIND_BANDS) == expected


@pytest.mark.parametrize(
    "inches, expected",
    [(0, R.LOW), (0.099, R.LOW), (0.10, R.MODERATE), (0.25, R.HIGH), (0.49, R.HIGH),
     (0.50, R.SEVERE), (1.00, R.SEVERE), (1.01, R.NO_TRAVEL)],
)
def test_rain_bands(inches, expected):
    assert classify(inches, RAIN_BANDS) == expected


@pytest.mark.parametrize(
    "inches, expected",
    [(0, R.LOW), (0.49, R.LOW), (0.5, R.MODERATE), (1.0, R.HIGH), (2.0, R.SEVERE),
     (3.0, R.SEVERE), (3.01, R.NO_TRAVEL)],
)
def test_snow_bands(inches, expected):
    assert classify(inches, SNOW_BANDS) == expected


class TestLoadRules:
    def test_55_mph_is_no_travel_for_any_load(self):
        assert wind_level(55, 0)[0] == R.NO_TRAVEL

    def test_45_to_54_with_heavy_load_is_no_travel(self):
        assert wind_level(45, 30_001)[0] == R.NO_TRAVEL
        assert wind_level(54, 45_000)[0] == R.NO_TRAVEL

    def test_45_to_54_at_exactly_30000_stays_severe(self):
        assert wind_level(50, 30_000)[0] == R.SEVERE

    def test_35_to_44_with_load_over_40000_is_severe(self):
        assert wind_level(35, 40_001)[0] == R.SEVERE
        assert wind_level(44, 40_001)[0] == R.SEVERE

    def test_35_to_44_at_exactly_40000_stays_high(self):
        assert wind_level(40, 40_000)[0] == R.HIGH

    def test_35_to_44_between_30k_and_40k_stays_high(self):
        # The 30k rule only applies to the 45–54 band.
        assert wind_level(40, 35_000)[0] == R.HIGH

    def test_load_rules_do_not_touch_lower_winds(self):
        assert wind_level(30, 80_000)[0] == R.MODERATE


class TestAssess:
    def test_worst_factor_wins(self):
        result = assess(Conditions(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6), LIGHT)
        assert result.level == R.HIGH
        assert result.factors == {"wind": R.LOW, "rain": R.HIGH, "snow": R.MODERATE}
        assert result.reasons == ["Rain"]

    def test_load_rule_reason_is_reported(self):
        result = assess(Conditions(wind_mph=38, rain_in_hr=0, snow_in_hr=0), 42_000)
        assert result.level == R.SEVERE
        assert "40,000 lb" in result.reasons[0]

    def test_calm_weather_has_no_reasons(self):
        result = assess(Conditions(wind_mph=5, rain_in_hr=0, snow_in_hr=0), LIGHT)
        assert result.level == R.LOW
        assert result.reasons == []

    def test_ties_list_every_driver(self):
        result = assess(Conditions(wind_mph=36, rain_in_hr=0.3, snow_in_hr=0), LIGHT)
        assert result.level == R.HIGH
        assert len(result.reasons) == 2
