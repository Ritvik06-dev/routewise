"""Phase 5.1: turn "what safety means to me" (plain English) into a ScoringProfile.

Flow:  user text --LLM (schema-enforced JSON)--> ParsedIntent --intent_to_profile()--> ScoringProfile

Design rule: the LLM only fills in a small, typed form (persona, mode, time, how important
each factor is on a 0-3 scale, which places are essential). It never invents weights or
formulas - our code does that. If the LLM fails, we fall back to keyword matching + presets.

Tests are in tests/test_intent.py.
"""
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from app.scoring import ScoringProfile

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

Persona = Literal["delivery_rider", "student", "tourist", "ev_driver", "general"]
TravelMode = Literal["two_wheeler", "driving", "cycling", "walking"]
TimeOfDay = Literal["unspecified", "morning", "afternoon", "evening", "night", "late_night"]
PlaceCategory = Literal["medical", "pharmacy", "police", "fuel", "ev_charging",
                        "food", "atm", "repair", "shop", "transit"]
Level = int  # 0 = don't care, 1 = nice to have, 2 = important, 3 = critical


# ---------------------------------------------------------------------------
# The "form" the LLM fills in (its JSON schema is sent to Ollama)
# ---------------------------------------------------------------------------
class FactorImportance(BaseModel):
    main_road: Level = Field(ge=0, le=3, description="prefer big, busy main roads")
    open_places: Level = Field(ge=0, le=3, description="shops/cafes/etc. open along the way")
    dark_gap: Level = Field(ge=0, le=3, description="avoid long stretches with nothing open")
    lighting: Level = Field(ge=0, le=3, description="well-lit streets")
    surveillance: Level = Field(ge=0, le=3, description="CCTV cameras")
    essentials: Level = Field(ge=0, le=3, description="passing the specific places requested")
    transit: Level = Field(ge=0, le=3, description="bus stops / metro nearby")


class ParsedIntent(BaseModel):
    # Field order = the order the model writes them. Essentials come BEFORE importance so
    # the model lists the places while the request is fresh, then rates the factors.
    # No default for essentials: a default made it optional, and the 4B model often skipped it.
    persona: Persona
    travel_mode: TravelMode
    time_of_day: TimeOfDay
    essentials: list[PlaceCategory] = Field(max_length=5)
    importance: FactorImportance


# Quick-select personas on the landing page, and the fallback when the LLM fails.
PERSONA_PRESETS: dict[str, ParsedIntent] = {
    "delivery_rider": ParsedIntent(
        persona="delivery_rider", travel_mode="two_wheeler", time_of_day="night",
        importance=FactorImportance(main_road=3, open_places=2, dark_gap=2, lighting=3,
                                    surveillance=1, essentials=3, transit=0),
        essentials=["fuel", "repair"]),
    "student": ParsedIntent(
        persona="student", travel_mode="walking", time_of_day="evening",
        importance=FactorImportance(main_road=2, open_places=3, dark_gap=3, lighting=3,
                                    surveillance=2, essentials=1, transit=2),
        essentials=["food"]),
    "tourist": ParsedIntent(
        persona="tourist", travel_mode="walking", time_of_day="evening",
        importance=FactorImportance(main_road=2, open_places=2, dark_gap=1, lighting=2,
                                    surveillance=2, essentials=3, transit=2),
        essentials=["police", "medical", "atm"]),
    "ev_driver": ParsedIntent(
        persona="ev_driver", travel_mode="driving", time_of_day="unspecified",
        importance=FactorImportance(main_road=2, open_places=1, dark_gap=1, lighting=1,
                                    surveillance=1, essentials=3, transit=0),
        essentials=["ev_charging"]),
    "general": ParsedIntent(
        persona="general", travel_mode="driving", time_of_day="unspecified",
        importance=FactorImportance(main_road=2, open_places=2, dark_gap=2, lighting=2,
                                    surveillance=2, essentials=0, transit=1),
        essentials=[]),
}

SYSTEM_PROMPT = """You convert a person's description of what makes a route feel safe into a JSON form.
The city is Bangalore, India. The text may be in English, Hindi or Hinglish. Fill in every field.

persona - pick the FIRST that applies, otherwise "general":
  delivery_rider: does delivery or gig work (Swiggy, Zomato, Blinkit, Zepto, Dunzo, courier)
  ev_driver: drives a fully electric or plug-in vehicle (EV, electric car/scooter, Ather,
    Nexon EV) or needs charging. Petrol, diesel, CNG and hybrid (self-charging) cars are
    NOT ev_driver: they are general and need fuel.
  student: mentions studying, college, university, school, hostel or PG
  tourist: visiting, travelling, first time in Bangalore, staying at a hotel
  general: everyone else - office commuters, cab drivers, joggers, cyclists, people going home
travel_mode: two_wheeler (bike, scooter, motorcycle) | driving (car, cab) | cycling | walking
  A car of any kind (petrol, diesel, CNG, hybrid, electric) is driving.
  If they don't say how they travel: delivery riders -> two_wheeler; anyone needing fuel or
  charging has a vehicle -> driving; students and tourists -> walking; everyone else -> driving.
time_of_day: unspecified | morning | afternoon | evening | night | late_night (after midnight)
importance: rate each factor 0-3 (0 = irrelevant for this person, 1 = nice to have,
  2 = important, 3 = explicitly demanded or critical for this persona).
  Do NOT give 0 just because a factor wasn't mentioned: infer from the persona, travel
  mode and time. Anyone travelling in the evening or at night needs lighting, dark_gap and
  open_places at 2 or more. Riders and drivers care about main_road. Walkers and students
  care about open_places, dark_gap and transit.
  main_road, open_places, dark_gap (long empty stretches), lighting, surveillance (CCTV),
  essentials (passing the specific places they need), transit (bus/metro)
essentials: EVERY place type the person names or asks for, only from:
  medical, pharmacy, police, fuel, ev_charging, food, atm, repair, shop, transit
  petrol / diesel / CNG / petrol pump / petrol bunk / fuel station -> fuel
  A hybrid needs fuel; a plug-in hybrid may ask for both fuel and ev_charging.
  mechanic / puncture / puncture wala / bike repair -> repair
  hospital / clinic / doctor -> medical       chemist / medical store -> pharmacy
  cafe / restaurant / dhaba / food stall / places to eat -> food
  charger / charging station / charging point -> ev_charging
  bus stop / bus / metro -> transit           ATM / cash -> atm
  If the person names one of these, it MUST be in the list. Use [] only if they name none.
  Do not add places they did not ask for.
Output JSON only."""


# ===========================================================================
# Map the LLM's answer onto scoring weights
# ===========================================================================

def importance_to_weight(level: int) -> float:
    """0-3 importance level -> relative weight. Each step up DOUBLES the weight:

        0 -> 0.0   (ignored)
        1 -> 1.0
        2 -> 2.0
        3 -> 4.0   (critical counts 4x a nice-to-have)

    Formula: 0 for level 0, otherwise 2 ** (level - 1).
    """
    if level == 0:
        return 0.0
    return 2.0 ** (level - 1)


def intent_to_profile(intent: ParsedIntent) -> ScoringProfile:
    """Build the ScoringProfile the scoring engine uses.

    1. weights = {factor: importance_to_weight(level)} for every field of
       intent.importance  (hint: intent.importance.model_dump() gives a dict)
    2. If intent.essentials is empty, set weights["essentials"] = 0.0
       (nothing to look for, so it shouldn't count)
    3. If every weight is 0, use the defaults: ScoringProfile().weights
    4. Return ScoringProfile(weights=weights, essentials=list(intent.essentials))

    weighted_total() normalizes weights later, so they don't need to sum to 1.
    """
    weights = {factor: importance_to_weight(level)
               for factor, level in intent.importance.model_dump().items()}
    if not intent.essentials:
        weights["essentials"] = 0.0
    if all(w == 0 for w in weights.values()):
        weights = ScoringProfile().weights
    return ScoringProfile(weights=weights, essentials=list(intent.essentials))


# ===========================================================================
# Plumbing: LLM client, parsing with retry + fallback, departure time
# ===========================================================================

class LLMClient(Protocol):
    """Anything that can return JSON text for a prompt + schema (Ollama now, hosted API later)."""
    model: str

    def generate_json(self, system: str, user: str, schema: dict) -> str: ...


class OllamaClient:
    def __init__(self, model: str | None = None, url: str | None = None,
                 timeout: float | None = None):
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen3:8b")
        self.url = (url or os.getenv("OLLAMA_URL", "http://localhost:11434")).rstrip("/")
        # generous default: the first call also loads the model into memory
        self.timeout = timeout or float(os.getenv("OLLAMA_TIMEOUT", "120"))
        self.last_stats: dict = {}   # timing breakdown of the most recent call

    def generate_json(self, system: str, user: str, schema: dict) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "format": schema,        # Ollama constrains decoding to this JSON schema
            "think": False,          # Qwen3: skip the reasoning block, we only want the JSON
            "stream": False,
            "keep_alive": "10m",     # keep the model loaded between requests
            # small context = less VRAM for the KV cache, so more of the model fits on the GPU
            "options": {"temperature": 0, "num_predict": 300, "num_ctx": 2048},
        }
        resp = httpx.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        # Ollama reports durations in nanoseconds
        ns = 1e9
        self.last_stats = {
            "load_s": data.get("load_duration", 0) / ns,
            "prompt_tokens": data.get("prompt_eval_count", 0),
            "prompt_s": data.get("prompt_eval_duration", 0) / ns,
            "output_tokens": data.get("eval_count", 0),
            "output_s": data.get("eval_duration", 0) / ns,
        }
        return data["message"]["content"]


@dataclass
class IntentResult:
    intent: ParsedIntent
    source: Literal["llm", "fallback"]
    latency_ms: float
    error: str | None = None


_PERSONA_KEYWORDS = {
    "delivery_rider": ["deliver", "rider", "swiggy", "zomato", "zepto", "blinkit", "dunzo",
                       "courier", "gig"],
    "ev_driver": [" ev ", " ev,", " ev.", "electric", "charging", "charger", "tesla", "nexon ev"],
    "student": ["student", "college", "hostel", "campus", "university", "school", "pg "],
    "tourist": ["tourist", "visiting", "first time", "new to bangalore", "hotel", "travel"],
}


def keyword_fallback(text: str) -> ParsedIntent:
    """No LLM available/valid: pick a persona preset from simple keywords."""
    t = f" {text.lower()} "
    # a (self-charging) hybrid runs on petrol: "charging" in it doesn't make it an EV
    hybrid = "hybrid" in t and "plug" not in t
    for persona, words in _PERSONA_KEYWORDS.items():
        if persona == "ev_driver" and hybrid:
            continue
        if any(w in t for w in words):
            return PERSONA_PRESETS[persona].model_copy(deep=True)
    return PERSONA_PRESETS["general"].model_copy(deep=True)


# Places only a motor vehicle needs (fuel: petrol/diesel/CNG/hybrid; ev_charging: EVs)
_VEHICLE_ESSENTIALS = {"fuel", "ev_charging"}


def fix_travel_mode(intent: ParsedIntent) -> ParsedIntent:
    """Sanity checks on the LLM's answer (our code decides, the LLM only suggests).

    1. Nobody on foot or a bicycle needs a petrol pump or a charger. "I need a fuel stop and
       a cafe" names no mode, and the small model sometimes picks walking, which turns a
       1-hour drive into a 4-hour walk. Any car or scooter needs fuel or charging, so we
       can't tell which: delivery riders get two_wheeler, everyone else driving. (Both use
       the same road network in GraphHopper, so the route is the same either way.)
       Bike repair stays allowed for cyclists, so "repair" is not in the list.
    2. Asking for fuel but not charging means a petrol/diesel/CNG/hybrid vehicle, not an EV.
    """
    if intent.travel_mode in ("walking", "cycling") and _VEHICLE_ESSENTIALS & set(intent.essentials):
        intent.travel_mode = "two_wheeler" if intent.persona == "delivery_rider" else "driving"
    if (intent.persona == "ev_driver" and "fuel" in intent.essentials
            and "ev_charging" not in intent.essentials):
        intent.persona = "general"
    return intent


def parse_intent(text: str, client: LLMClient | None = None, retries: int = 1) -> IntentResult:
    """LLM first (schema-enforced + Pydantic-validated), keyword fallback if it fails."""
    client = client or OllamaClient()
    schema = ParsedIntent.model_json_schema()
    start = time.perf_counter()
    error = None
    for _ in range(retries + 1):
        try:
            raw = client.generate_json(SYSTEM_PROMPT, text, schema)
            intent = ParsedIntent.model_validate_json(raw)
            intent.essentials = list(dict.fromkeys(intent.essentials))   # drop duplicates
            intent = fix_travel_mode(intent)
            return IntentResult(intent, "llm", (time.perf_counter() - start) * 1000)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            # Ollama is down or too slow: retrying would only double the wait
            error = f"{type(exc).__name__}: {exc}"[:300]
            break
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            error = f"{type(exc).__name__}: {exc}"[:300]   # bad output: worth one retry
    return IntentResult(keyword_fallback(text), "fallback",
                        (time.perf_counter() - start) * 1000, error)


# Representative clock time for each time-of-day bucket (Bangalore local time)
_BUCKET_HOUR = {"morning": 9, "afternoon": 14, "evening": 19, "night": 22, "late_night": 1}


def departure_for(intent: ParsedIntent, now: datetime | None = None) -> datetime:
    """When to evaluate the route: now, or the next occurrence of the requested time."""
    now = now or datetime.now()
    if intent.time_of_day == "unspecified":
        return now.replace(second=0, microsecond=0)
    candidate = now.replace(hour=_BUCKET_HOUR[intent.time_of_day], minute=0,
                            second=0, microsecond=0)
    return candidate if candidate >= now else candidate + timedelta(days=1)
