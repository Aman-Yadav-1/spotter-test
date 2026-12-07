from datetime import datetime, timedelta, timezone

import pytest
from rest_framework.test import APIClient

DENVER = {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9903}
CHICAGO = {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298}


@pytest.fixture(autouse=True)
def mock_upstreams(settings):
    settings.MOCK_UPSTREAMS = True


@pytest.fixture
def client():
    return APIClient()


def soon(hours=1):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def plan(client, **overrides):
    body = {"origin": DENVER, "destination": CHICAGO, "departure": soon(), "load_lb": 42_000}
    body.update(overrides)
    return client.post("/api/plan", body, format="json")


class TestPlan:
    def test_returns_three_ranked_routes_with_checkpoints(self, client):
        resp = plan(client)
        assert resp.status_code == 200, resp.content
        data = resp.json()
        assert len(data["routes"]) == 3
        assert sorted(r["rank"] for r in data["routes"]) == [1, 2, 3]
        assert data["spacing_mi"] == 50  # ~1,000 mi trip
        assert data["demo_data"] is True

        best = next(r for r in data["routes"] if r["id"] == data["recommended_route_id"])
        assert best["rank"] == 1
        cp = best["checkpoints"][0]
        assert {"mile", "lat", "lon", "eta", "risk", "weather", "reasons"} <= cp.keys()

    def test_checkpoint_miles_sum_to_route_length(self, client):
        for route in plan(client).json()["routes"]:
            covered = sum(cp["covers_mi"] for cp in route["checkpoints"])
            assert covered == pytest.approx(route["distance_mi"], abs=0.2)

    def test_etas_increase_along_route(self, client):
        for route in plan(client).json()["routes"]:
            etas = [cp["eta"] for cp in route["checkpoints"]]
            assert etas == sorted(etas)

    def test_recommended_route_is_best_by_spec_order(self, client):
        data = plan(client).json()

        def key(r):
            m = r["summary"]["miles_by_risk"]
            return (m["no_travel"], m["severe"], m["high"], r["summary"]["average_risk"], r["duration_s"])

        assert min(data["routes"], key=key)["id"] == data["recommended_route_id"]

    def test_heavier_load_never_lowers_risk(self, client):
        light = plan(client, load_lb=10_000).json()
        heavy = plan(client, load_lb=45_000).json()
        order = ["low", "moderate", "high", "severe", "no_travel"]
        for lr, hr in zip(light["routes"], heavy["routes"]):
            for lc, hc in zip(lr["checkpoints"], hr["checkpoints"]):
                assert order.index(hc["risk"]) >= order.index(lc["risk"])

    def test_rejects_past_departure(self, client):
        resp = plan(client, departure=soon(-5))
        assert resp.status_code == 400
        assert "departure" in resp.json()

    def test_rejects_departure_beyond_forecast(self, client):
        assert plan(client, departure=soon(24 * 20)).status_code == 400

    def test_rejects_missing_load(self, client):
        body = {"origin": DENVER, "destination": CHICAGO, "departure": soon()}
        assert client.post("/api/plan", body, format="json").status_code == 400

    def test_geocodes_text_only_places(self, client):
        resp = plan(client, origin={"label": "Denver"})
        assert resp.status_code == 200
        assert resp.json()["origin"]["lat"] == pytest.approx(39.7392)

    def test_unknown_place_is_a_clear_error(self, client):
        resp = plan(client, origin={"label": "Nowhereville"})
        assert resp.status_code == 422
        assert "origin" in resp.json()["detail"]


class TestHeatmap:
    def test_returns_49_hourly_frames_aligned_with_points(self, client):
        resp = client.get(
            "/api/heatmap", {"bbox": "-105,39,-87,42", "start": soon(), "load_lb": 20_000}
        )
        assert resp.status_code == 200, resp.content
        data = resp.json()
        assert len(data["frames"]) == 49
        assert all(len(f) == len(data["points"]) for f in data["frames"])
        assert {v for f in data["frames"] for v in f} <= {-1, 0, 1, 2, 3, 4}

    def test_rejects_bad_bbox(self, client):
        resp = client.get("/api/heatmap", {"bbox": "a,b", "start": soon(), "load_lb": 1})
        assert resp.status_code == 400


def test_geocode_needs_three_characters(client):
    assert client.get("/api/geocode", {"q": "de"}).json() == {"results": []}
    assert client.get("/api/geocode", {"q": "denver"}).json()["results"][0]["label"].startswith("Denver")
