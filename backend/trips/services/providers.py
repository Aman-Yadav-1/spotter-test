"""Single place that decides which upstream clients the app talks to."""

from django.conf import settings

from .ors import OrsClient
from .weather import WeatherClient


def using_mock_upstreams() -> bool:
    return settings.MOCK_UPSTREAMS


def ors_client():
    if settings.MOCK_UPSTREAMS:
        from .fakes import FakeOrsClient

        return FakeOrsClient()
    return OrsClient()


def weather_client():
    if settings.MOCK_UPSTREAMS:
        from .fakes import FakeWeatherClient

        return FakeWeatherClient()
    return WeatherClient()
