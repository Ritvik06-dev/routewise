"""Phase 7.2: safety-biased routing - formulas (TODO(Ritvik)) + how the engine uses them.
No GraphHopper or database needed: those calls are faked."""
from datetime import datetime

import httpx
import pytest

from app import engine
from app.routing import Route
from app.safety_routing import (MEDIUM_ROADS, MINOR_ROADS, safety_custom_model,
                                safety_strength)
from app.scoring import ScoringProfile

RIDER_WEIGHTS = {"main_road": 4, "lighting": 4, "dark_gap": 2, "open_places": 2,
                 "surveillance": 1, "essentials": 4, "transit": 0}


# ---------------------------------------------------------------- safety_strength
def test_strength_is_share_of_road_sensitive_weight():
    assert safety_strength(ScoringProfile(weights=RIDER_WEIGHTS)) == pytest.approx(12 / 17)


def test_strength_is_zero_when_only_essentials_matter():
    assert safety_strength(ScoringProfile(weights={"essentials": 4, "transit": 1})) == 0.0


def test_strength_with_no_weights_is_zero():
    assert safety_strength(ScoringProfile(weights={"main_road": 0, "lighting": 0})) == 0.0


def test_strength_is_one_when_everything_is_road_sensitive():
    assert safety_strength(ScoringProfile(weights={"main_road": 1, "lighting": 3})) == pytest.approx(1.0)


# ---------------------------------------------------------------- safety_custom_model
def test_custom_model_shape():
    model = safety_custom_model(1.0)
    assert list(model) == ["priority"]
    first, second = model["priority"]
    assert first == {"if": MINOR_ROADS, "multiply_by": pytest.approx(0.3)}
    assert second == {"else_if": MEDIUM_ROADS, "multiply_by": pytest.approx(0.65)}


def test_custom_model_scales_with_strength():
    minor_half = safety_custom_model(0.5)["priority"][0]["multiply_by"]
    assert minor_half == pytest.approx(0.65)
    assert safety_custom_model(0.0)["priority"][0]["multiply_by"] == pytest.approx(1.0)


# ---------------------------------------------------------------- engine plumbing
def _route(km: float, minutes: float, origin: str = "default") -> Route:
    return Route(distance_m=km * 1000, duration_s=minutes * 60,
                 coordinates=[(77.6, 12.9), (77.6, 12.95)], origin=origin)


def test_safety_search_adds_new_routes_and_skips_duplicates(monkeypatch):
    calls = []

    def fake_get_routes(start, end, profile="car", max_paths=3, custom_model=None,
                        origin="default"):
        calls.append(custom_model)
        if custom_model is None:
            return [_route(10, 20), _route(11, 22)]
        return [_route(10.02, 20.1, origin), _route(12, 23, origin)]   # 1st = duplicate

    monkeypatch.setattr(engine, "get_routes", fake_get_routes)
    routes = engine.candidate_routes((12.9, 77.6), (13.0, 77.6),
                                     ScoringProfile(weights=RIDER_WEIGHTS), "car")
    assert len(calls) == 2 and calls[1]["priority"]
    assert [r.origin for r in routes] == ["default", "default", "safety_search"]


def test_no_safety_search_when_user_does_not_care_about_roads(monkeypatch):
    calls = []
    monkeypatch.setattr(engine, "get_routes",
                        lambda *a, **k: calls.append(k) or [_route(10, 20)])
    engine.candidate_routes((12.9, 77.6), (13.0, 77.6),
                            ScoringProfile(weights={"essentials": 1}), "car")
    assert len(calls) == 1


def test_failed_safety_search_keeps_default_routes(monkeypatch):
    def fake_get_routes(*a, custom_model=None, **k):
        if custom_model:
            raise httpx.ConnectError("graphhopper down")
        return [_route(10, 20)]

    monkeypatch.setattr(engine, "get_routes", fake_get_routes)
    routes = engine.candidate_routes((12.9, 77.6), (13.0, 77.6),
                                     ScoringProfile(weights=RIDER_WEIGHTS), "car")
    assert len(routes) == 1


def test_get_routes_sends_custom_model_without_ch(monkeypatch):
    from app import routing
    sent = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"paths": [{"distance": 1000, "time": 60000,
                               "points": {"coordinates": [[77.6, 12.9], [77.61, 12.9]]},
                               "details": {"road_class": [[0, 1, "primary"]]}}]}

    def fake_post(url, json, timeout):
        sent.update(json)
        return FakeResponse()

    monkeypatch.setattr(routing.httpx, "post", fake_post)
    model = {"priority": [{"if": MINOR_ROADS, "multiply_by": 0.5}]}
    [route] = routing.get_routes((12.9, 77.6), (12.9, 77.61), profile="foot", max_paths=1,
                                 custom_model=model, origin="safety_search")
    assert sent["custom_model"] == model and sent["ch.disable"] is True
    assert "algorithm" not in sent and sent["profile"] == "foot"
    assert route.origin == "safety_search"


def test_walking_has_no_traffic_slowdown():
    from app.sampling import sample_route
    coords = [(77.6, 12.9), (77.6, 12.9 + 1000 / 111_194.93)]
    rush_hour = datetime(2026, 12, 16, 18, 0)
    samples = sample_route(coords, duration_s=720, departure=rush_hour, slowdown=1.0)
    assert (samples[-1].eta - rush_hour).total_seconds() == pytest.approx(720, abs=1)
