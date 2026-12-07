from datetime import timedelta

from rest_framework import serializers

from .services.weather import forecast_horizon
from .planner import utc_now

MAX_LOAD_LB = 100_000
# Allow a little slack so "depart now" submitted a few minutes late still works.
PAST_DEPARTURE_GRACE = timedelta(hours=1)


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False)
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate(self, attrs):
        if ("lat" in attrs) != ("lon" in attrs):
            raise serializers.ValidationError("Provide both lat and lon, or neither.")
        return attrs


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)

    def validate_departure(self, value):
        now = utc_now()
        if value < now - PAST_DEPARTURE_GRACE:
            raise serializers.ValidationError("Departure time is in the past.")
        # Leave a day of forecast for the trip itself.
        if value > forecast_horizon(now) - timedelta(days=1):
            raise serializers.ValidationError("Forecasts only cover the next two weeks.")
        return value


class HeatmapRequestSerializer(serializers.Serializer):
    bbox = serializers.CharField()
    start = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)

    def validate_bbox(self, value):
        try:
            min_lon, min_lat, max_lon, max_lat = (float(v) for v in value.split(","))
        except ValueError:
            raise serializers.ValidationError("Expected 'minLon,minLat,maxLon,maxLat'.")
        if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
            raise serializers.ValidationError("Invalid bounding box.")
        if max_lat - min_lat > 30 or max_lon - min_lon > 60:
            raise serializers.ValidationError("Area is too large for a corridor heatmap.")
        return [min_lon, min_lat, max_lon, max_lat]
