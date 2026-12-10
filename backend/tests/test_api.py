"""Phase 5.3 API tests. No Ollama, GraphHopper or PostGIS needed: those are faked."""
import json
import os
from datetime import datetime

os.environ["WARMUP_LLM"] = "0"

import pytest
from fastapi.testclient import TestClient

from app import api
from app.engine import ScoredRoute
from app.routing import Route
from app.sampling import sample_route
from app.scoring import score_route
from app.spatial import NearbyPOI, RoadInfo

client = TestClient(api.app)

RIDER_JSON = json.dumps({
    "persona": "delivery_rider", "travel_mode": "two_wheeler", "time_of_day": "night",
    "essentials": ["fuel", "repair"],
    "importance": {"main_road": 3, "open_places": 2, "dark_gap": 2, "lighting": 3,
                   "surveillance": 1, "essentials": 3, "transit": 0},
})
NIGHT = datetime(2026, 12, 10, 22, 0)
START = {"lat": 12.9250, "lon": 77.5938}
END = {"lat": 13.0358, "lon": 77.5970}


class FakeLLM:
    model = "fake"

    def generate_json(self, system, user, schema):
        return RIDER_JSON


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    api.app.dependency_overrides.clear()


def _fake_route(km: float, n_open: int, minutes: float) -> ScoredRoute:
    coords = [(77.6, 12.9), (77.6, 12.9 + km * 1000 / 111_194.93)]
    route = Route(distance_m=km * 1000, duration_s=minutes * 60 / 1.2, coordinates=coords,
                  road_class_spans=[(0, 1, "primary")])
    samples = sample_route(coords, route.duration_s, NIGHT)
    step = km * 1000 / (n_open + 1)
    pois = [NearbyPOI(i, cat, None, f"Place {i}", 77.6, 12.9, 0, step * (i + 1), 10.0, True, "osm")
            for i, cat in enumerate((["food", "fuel", "medical", "surveillance"] * 10)[:n_open])]
    roads = [RoadInfo("primary", None)] * len(samples)
    return ScoredRoute(route, score_route(route, samples, pois, roads), pois, samples)


def test_personas_lists_the_four_chips():
    r = client.get("/personas")
    assert r.status_code == 200
    ids = {p["id"] for p in r.json()}
    assert ids == {"delivery_rider", "student", "tourist", "ev_driver"}


def test_parse_intent_returns_normalized_profile():
    api.app.dependency_overrides[api.get_llm] = lambda: FakeLLM()
    r = client.post("/parse-intent", json={"text": "Swiggy rider at night, need petrol"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "llm" and body["intent"]["persona"] == "delivery_rider"
    assert sum(body["profile"]["weights"].values()) == pytest.approx(1.0, abs=0.01)


def test_parse_intent_rejects_empty_text():
    assert client.post("/parse-intent", json={"text": ""}).status_code == 422


def test_compare_rejects_points_outside_bangalore():
    api.app.dependency_overrides[api.get_db] = lambda: None
    mumbai = {"lat": 19.07, "lon": 72.88}
    r = client.post("/routes/compare", json={"start": mumbai, "end": END})
    assert r.status_code == 422


def test_compare_returns_fastest_and_safest(monkeypatch):
    api.app.dependency_overrides[api.get_db] = lambda: None
    quick_dark = _fake_route(km=5, n_open=2, minutes=12)
    slower_lively = _fake_route(km=5.5, n_open=20, minutes=14)
    monkeypatch.setattr(api, "evaluate_trip", lambda *a, **k: [quick_dark, slower_lively])

    r = client.post("/routes/compare", json={"start": START, "end": END,
                                             "persona": "student",
                                             "departure": "2026-12-10T22:00:00"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["fastest_id"] == 0 and body["safest_id"] == 1
    assert body["same_route"] is False and body["extra_minutes"] > 0
    route = body["routes"][1]
    assert route["geometry"]["type"] == "LineString"
    assert {p["color"] for p in route["pins"]} <= {"red", "blue", "yellow", "green"}
    assert route["factors"] and 0 <= route["score"] <= 100


def test_compare_unknown_persona_is_422(monkeypatch):
    api.app.dependency_overrides[api.get_db] = lambda: None
    r = client.post("/routes/compare", json={"start": START, "end": END, "persona": "pirate"})
    assert r.status_code == 422


def test_geocode_without_key_explains_how_to_fix(monkeypatch):
    monkeypatch.delenv("GEOAPIFY_API_KEY", raising=False)
    r = client.get("/geocode", params={"q": "Koramangala"})
    assert r.status_code == 503 and "GEOAPIFY_API_KEY" in r.json()["detail"]
