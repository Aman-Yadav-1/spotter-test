from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .planner import TripRequest, corridor_heatmap, plan_trip
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer
from .services.errors import UpstreamError
from .services.ors import OrsClient, Place
from .services.providers import ors_client


def exception_handler(exc, context):
    """Upstream failures become a clean `{detail}` with a meaningful status."""
    if isinstance(exc, UpstreamError):
        return Response({"detail": exc.message}, status=exc.status)
    return drf_exception_handler(exc, context)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 3:
        return Response({"results": []})
    places = ors_client().geocode(query)
    return Response({"results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]})


@api_view(["POST"])
def plan(request):
    data = PlanRequestSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data

    ors = ors_client()
    trip = TripRequest(
        origin=_resolve_place(ors, v["origin"], "origin"),
        destination=_resolve_place(ors, v["destination"], "destination"),
        departure=v["departure"],
        load_lb=v["load_lb"],
    )
    return Response(plan_trip(trip, ors=ors))


@api_view(["GET"])
def heatmap(request):
    data = HeatmapRequestSerializer(data=request.query_params)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    response = Response(corridor_heatmap(v["bbox"], v["start"], v["load_lb"]))
    response["Cache-Control"] = "public, max-age=600"
    return response


def _resolve_place(ors: OrsClient, place: dict, field: str) -> Place:
    """Use coordinates from autocomplete when present, otherwise geocode the text."""
    if "lat" in place:
        return Place(label=place["label"], lat=place["lat"], lon=place["lon"])
    matches = ors.geocode(place["label"], size=1)
    if not matches:
        raise UpstreamError(f"Couldn't find the {field} “{place['label']}”.", status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    return matches[0]
