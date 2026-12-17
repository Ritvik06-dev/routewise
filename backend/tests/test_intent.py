"""Phase 5.1 tests. No Ollama needed: a fake LLM client returns canned answers."""
import json
from datetime import datetime

import pytest

from app.intent import (PERSONA_PRESETS, FactorImportance, ParsedIntent, departure_for,
                        fix_travel_mode, importance_to_weight, intent_to_profile, keyword_fallback,
                        parse_intent)
from app.scoring import ScoringProfile


class FakeClient:
    model = "fake"

    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.calls = 0

    def generate_json(self, system, user, schema):
        self.calls += 1
        return self.replies.pop(0)


RIDER_JSON = json.dumps({
    "persona": "delivery_rider", "travel_mode": "two_wheeler", "time_of_day": "night",
    "importance": {"main_road": 3, "open_places": 2, "dark_gap": 2, "lighting": 3,
                   "surveillance": 1, "essentials": 3, "transit": 0},
    "essentials": ["fuel", "repair", "fuel"],
})


# ---------------------------------------------------------------- importance_to_weight
@pytest.mark.parametrize("level, weight", [(0, 0.0), (1, 1.0), (2, 2.0), (3, 4.0)])
def test_importance_doubles_each_level(level, weight):
    assert importance_to_weight(level) == pytest.approx(weight)


# ---------------------------------------------------------------- intent_to_profile
def test_profile_from_rider_intent():
    profile = intent_to_profile(PERSONA_PRESETS["delivery_rider"])
    assert profile.weights["main_road"] == pytest.approx(4.0)
    assert profile.weights["surveillance"] == pytest.approx(1.0)
    assert profile.weights["transit"] == pytest.approx(0.0)
    assert profile.essentials == ["fuel", "repair"]


def test_profile_ignores_essentials_weight_when_nothing_requested():
    intent = PERSONA_PRESETS["general"].model_copy(deep=True)
    intent.importance.essentials = 3
    intent.essentials = []
    assert intent_to_profile(intent).weights["essentials"] == 0.0


def test_profile_falls_back_to_defaults_when_everything_is_zero():
    intent = PERSONA_PRESETS["general"].model_copy(deep=True)
    intent.importance = FactorImportance(main_road=0, open_places=0, dark_gap=0, lighting=0,
                                         surveillance=0, essentials=0, transit=0)
    assert intent_to_profile(intent).weights == ScoringProfile().weights


def test_profile_covers_every_factor():
    profile = intent_to_profile(PERSONA_PRESETS["student"])
    assert set(profile.weights) == set(FactorImportance.model_fields)


# ---------------------------------------------------------------- parsing plumbing
def test_parse_uses_llm_answer_and_dedupes_essentials():
    result = parse_intent("night delivery rider", client=FakeClient(RIDER_JSON))
    assert result.source == "llm"
    assert result.intent.persona == "delivery_rider"
    assert result.intent.essentials == ["fuel", "repair"]


def test_parse_retries_once_after_invalid_json():
    client = FakeClient("not json at all", RIDER_JSON)
    result = parse_intent("night delivery rider", client=client)
    assert result.source == "llm" and client.calls == 2


def test_parse_falls_back_to_keywords_when_llm_keeps_failing():
    bad = json.dumps({"persona": "astronaut"})
    result = parse_intent("I do Swiggy deliveries at night", client=FakeClient(bad, bad))
    assert result.source == "fallback"
    assert result.intent.persona == "delivery_rider"
    assert result.error


def test_timeout_falls_back_immediately_without_retry():
    import httpx

    class SlowClient(FakeClient):
        def generate_json(self, system, user, schema):
            self.calls += 1
            raise httpx.ReadTimeout("timed out")

    client = SlowClient()
    result = parse_intent("I'm a tourist", client=client)
    assert result.source == "fallback" and client.calls == 1
    assert result.intent.persona == "tourist"


def test_importance_out_of_range_is_rejected():
    data = json.loads(RIDER_JSON)
    data["importance"]["lighting"] = 9
    with pytest.raises(ValueError):
        ParsedIntent.model_validate(data)


def test_keyword_fallback_defaults_to_general():
    assert keyword_fallback("just get me home").persona == "general"
    assert keyword_fallback("I'm a college student").persona == "student"


def test_departure_is_next_occurrence_of_bucket():
    now = datetime(2026, 12, 10, 23, 30)
    night = PERSONA_PRESETS["delivery_rider"]                      # 22:00 bucket
    assert departure_for(night, now) == datetime(2026, 12, 11, 22, 0)
    late = night.model_copy(update={"time_of_day": "late_night"})  # 01:00 bucket
    assert departure_for(late, now) == datetime(2026, 12, 11, 1, 0)


def _intent(mode: str, essentials: list[str]) -> ParsedIntent:
    return PERSONA_PRESETS["general"].model_copy(
        update={"travel_mode": mode, "essentials": essentials}, deep=True)


@pytest.mark.parametrize("persona, mode, essentials, expected", [
    ("general", "walking", ["fuel", "food"], "driving"),      # "I need a fuel stop and a cafe"
    ("delivery_rider", "walking", ["fuel"], "two_wheeler"),
    ("general", "cycling", ["fuel"], "driving"),
    ("ev_driver", "walking", ["ev_charging"], "driving"),
    ("general", "cycling", ["repair"], "cycling"),            # bike repair is fine on a bicycle
    ("student", "walking", ["food", "pharmacy"], "walking"),
    ("general", "driving", ["fuel"], "driving"),
    ("ev_driver", "two_wheeler", ["ev_charging"], "two_wheeler"),  # Ather scooter keeps its mode
])
def test_fix_travel_mode(persona, mode, essentials, expected):
    intent = _intent(mode, essentials).model_copy(update={"persona": persona})
    assert fix_travel_mode(intent).travel_mode == expected


@pytest.mark.parametrize("essentials, expected", [
    (["fuel"], "general"),                   # petrol / diesel / hybrid car, not an EV
    (["ev_charging"], "ev_driver"),
    (["fuel", "ev_charging"], "ev_driver"),  # plug-in hybrid
])
def test_fuel_only_driver_is_not_ev(essentials, expected):
    intent = _intent("driving", essentials).model_copy(update={"persona": "ev_driver"})
    assert fix_travel_mode(intent).persona == expected


@pytest.mark.parametrize("text, persona", [
    ("I drive a Toyota hybrid, need a petrol pump", "general"),
    ("self-charging hybrid car, going home", "general"),
    ("plug-in hybrid, need a charging point", "ev_driver"),
    ("my EV battery is low", "ev_driver"),
    ("I have a petrol car and need fuel", "general"),
    ("going to Seven Hills hospital", "general"),   # "Seven" must not match "ev"
])
def test_keyword_fallback_car_types(text, persona):
    assert keyword_fallback(text).persona == persona


def test_parse_applies_travel_mode_fix():
    walker_wanting_fuel = json.loads(RIDER_JSON) | {"persona": "general", "travel_mode": "walking",
                                                    "essentials": ["fuel", "food"]}
    result = parse_intent("I need a fuel stop and a cafe to eat",
                          FakeClient(json.dumps(walker_wanting_fuel)))
    assert result.intent.travel_mode == "driving"
