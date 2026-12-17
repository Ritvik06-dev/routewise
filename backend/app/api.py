"""Phase 5.3: the HTTP API the frontend talks to.

Run (from the repo root, venv active):
    uvicorn app.api:app --reload --app-dir backend
Interactive docs:  http://localhost:8000/docs
"""
import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.db import get_conn
from app.engine import ScoredRoute, choose_routes, evaluate_trip, travel_minutes
from app.intent import (PERSONA_PRESETS, LLMClient, OllamaClient, ParsedIntent, TravelMode,
                        departure_for, intent_to_profile, parse_intent)
from app.routing import GRAPHHOPPER_URL
from app.scoring import ScoringProfile
from app.stops import plan_stops
from app.traffic import api_key as traffic_api_key

# show routewise.* INFO/WARNING lines (e.g. TomTom answers) in the uvicorn terminal
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # httpx logs full URLs = our API keys

WEST, SOUTH, EAST, NORTH = 77.40, 12.80, 77.85, 13.15      # our Bangalore extract
CITY_CENTRE = (77.5946, 12.9716)                            # (lon, lat) MG Road area

# GraphHopper profile per travel mode (two-wheelers use the car network)
VEHICLE_FOR_MODE = {"two_wheeler": "car", "driving": "car", "cycling": "bike", "walking": "foot"}

# Map pin colours from the original spec
PIN_COLOR = {"medical": "red", "pharmacy": "red", "surveillance": "blue",
             "fuel": "yellow", "ev_charging": "yellow"}
DEFAULT_PIN_COLOR = "green"          # open shops, food, ATMs, repair, police, transit
NO_PIN = {"lighting"}                # 6,000+ lamps would bury the map

PERSONA_INFO = {
    "delivery_rider": ("Delivery Rider", "Night shifts on a two-wheeler: fuel, repair, lit main roads"),
    "student": ("Student", "Walking home in the evening: open places, lighting, transit"),
    "tourist": ("Tourist", "New to the city: police, hospitals, ATMs nearby"),
    "ev_driver": ("EV Driver", "Charging stations along the way"),
}


# ---------------------------------------------------------------------------
# Startup: load the LLM in the background so the first user doesn't wait ~15 s
# ---------------------------------------------------------------------------
_llm: OllamaClient | None = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = OllamaClient()
    return _llm


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.llm_warm = False
    if os.getenv("WARMUP_LLM", "1") != "0":
        def warm():
            result = parse_intent("hello", client=get_llm())
            app.state.llm_warm = result.source == "llm"
        threading.Thread(target=warm, daemon=True).start()
    yield


app = FastAPI(title="RouteWise API", version="0.5.0", lifespan=lifespan,
              description="Build your own definition of a safe route - Bangalore.")
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


def get_db():
    try:
        conn = get_conn()
    except psycopg.OperationalError:
        raise HTTPException(503, "Database is not reachable - run: docker compose up -d")
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Request / response shapes (these become the OpenAPI schema -> TypeScript types)
# ---------------------------------------------------------------------------
class LatLon(BaseModel):
    lat: float = Field(ge=SOUTH, le=NORTH, description="must be inside Bangalore")
    lon: float = Field(ge=WEST, le=EAST, description="must be inside Bangalore")


class PersonaOut(BaseModel):
    id: str
    label: str
    description: str
    intent: ParsedIntent


class ProfileOut(BaseModel):
    weights: dict[str, float]          # normalized: sums to 1
    essentials: list[str]


class ParseRequest(BaseModel):
    text: str = Field(min_length=2, max_length=500)


class ParseResponse(BaseModel):
    intent: ParsedIntent
    profile: ProfileOut
    source: str                        # "llm" | "fallback"
    latency_ms: float
    error: str | None
    departure: datetime


class Place(BaseModel):
    name: str
    lat: float
    lon: float


class CompareRequest(BaseModel):
    start: LatLon
    end: LatLon
    intent: ParsedIntent | None = Field(None, description="from /parse-intent; wins over persona")
    persona: str | None = Field(None, description="quick-select persona id, e.g. 'student'")
    departure: datetime | None = Field(None, description="local Bangalore time; default from intent")


class FactorOut(BaseModel):
    name: str
    score: float
    weight: float
    contribution: float
    confidence: float
    detail: str


class PinOut(BaseModel):
    lat: float
    lon: float
    category: str
    subtype: str | None
    name: str | None
    is_open: bool
    hours_source: str
    color: str
    along_m: float


class StopOptionOut(BaseModel):
    osm_id: int
    category: str
    subtype: str | None
    name: str | None
    lat: float
    lon: float
    along_m: float                     # how far into the trip
    dist_m: float                      # how far off the route
    eta: datetime                      # when you get there
    open_until: datetime | None        # None = 24/7
    hours_source: str                  # "osm" (real hours) | "assumed" (our guess)


class StopPlanOut(BaseModel):
    category: str
    options: list[StopOptionOut]       # best first; empty = nothing open on this route


class RouteOut(BaseModel):
    id: int
    origin: str                        # "default" | "safety_search" (found by our biased search)
    distance_m: float
    minutes: float                     # with traffic (TomTom) or the city slowdown factor
    timing: str = "estimated"          # "traffic" | "traffic_area" (TomTom) | "estimated"
    score: float
    confidence: float
    factors: list[FactorOut]
    stats: dict
    geometry: dict                     # GeoJSON LineString
    pins: list[PinOut]
    stops: list[StopPlanOut] = []      # Phase 6.7: places to stop at for the essentials


class CompareResponse(BaseModel):
    fastest_id: int
    safest_id: int
    same_route: bool
    extra_minutes: float               # safest minus fastest
    travel_mode: TravelMode            # so the UI can show which mode the times are for
    departure: datetime
    profile: ProfileOut
    routes: list[RouteOut]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _profile_out(profile: ScoringProfile) -> ProfileOut:
    total = sum(profile.weights.values()) or 1.0
    return ProfileOut(weights={k: round(w / total, 3) for k, w in profile.weights.items()},
                      essentials=list(profile.essentials))


def _stops_out(r: ScoredRoute, essentials: list[str]) -> list[StopPlanOut]:
    plans = plan_stops(r.pois, r.samples, essentials, r.route.distance_m)
    return [StopPlanOut(category=plan.category, options=[
                StopOptionOut(osm_id=o.poi.osm_id, category=o.poi.category, subtype=o.poi.subtype,
                              name=o.poi.name, lat=round(o.poi.lat, 6), lon=round(o.poi.lon, 6),
                              along_m=round(o.poi.along_m), dist_m=round(o.poi.dist_m),
                              eta=o.eta.replace(second=0, microsecond=0),
                              open_until=o.open_until, hours_source=o.poi.hours_source)
                for o in plan.options])
            for plan in plans]


def _route_out(i: int, r: ScoredRoute, essentials: list[str] | None = None) -> RouteOut:
    pins = [PinOut(lat=round(p.lat, 6), lon=round(p.lon, 6), category=p.category, subtype=p.subtype, name=p.name,
                   is_open=p.is_open, hours_source=p.hours_source,
                   color=PIN_COLOR.get(p.category, DEFAULT_PIN_COLOR), along_m=round(p.along_m))
            for p in r.pois if p.category not in NO_PIN]
    return RouteOut(
        id=i,
        origin=r.route.origin,
        distance_m=round(r.route.distance_m),
        minutes=round(travel_minutes(r), 1),
        timing=r.timing,
        score=r.score.total,
        confidence=r.score.confidence,
        factors=[FactorOut(name=f.name, score=round(f.score, 3), weight=round(f.weight, 3),
                           contribution=round(f.contribution, 1),
                           confidence=round(f.confidence, 3), detail=f.detail)
                 for f in r.score.factors],
        stats=r.score.stats,
        # 6 decimals ~ 10 cm: plenty for a map, and keeps the response small
        geometry={"type": "LineString",
                  "coordinates": [[round(x, 6), round(y, 6)] for x, y in r.route.coordinates]},
        pins=pins,
        stops=_stops_out(r, essentials or []),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    status = {"db": False, "graphhopper": False, "llm_model": get_llm().model,
              "llm_warm": getattr(app.state, "llm_warm", False)}
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1")
        status["db"] = True
    except psycopg.Error:
        pass
    try:
        status["graphhopper"] = httpx.get(f"{GRAPHHOPPER_URL}/info", timeout=2).is_success
    except httpx.HTTPError:
        pass
    status["traffic_key"] = traffic_api_key() is not None    # Phase 6.8 (never the key itself)
    status["ok"] = status["db"] and status["graphhopper"]
    return status


@app.get("/personas", response_model=list[PersonaOut])
def personas():
    return [PersonaOut(id=pid, label=label, description=desc, intent=PERSONA_PRESETS[pid])
            for pid, (label, desc) in PERSONA_INFO.items()]


@app.post("/parse-intent", response_model=ParseResponse)
def parse(req: ParseRequest, llm: LLMClient = Depends(get_llm)):
    result = parse_intent(req.text, client=llm)
    return ParseResponse(intent=result.intent,
                         profile=_profile_out(intent_to_profile(result.intent)),
                         source=result.source, latency_ms=round(result.latency_ms),
                         error=result.error, departure=departure_for(result.intent))


# Local shorthand the geocoder doesn't know ("MG Road" is "Mahatma Gandhi Road" in OSM)
BANGALORE_ABBREVIATIONS = {
    r"\bmg\b": "mahatma gandhi",
    r"\bkr puram\b": "krishnarajapuram",
    r"\bkr market\b": "krishna rajendra market",
    r"\bcbd\b": "central business district",
    r"\brd\b": "road",
    r"\bblr\b": "bengaluru",
}


def expand_query(q: str) -> str:
    """Lower-case, expand local abbreviations, tidy spaces: 'MG Rd' -> 'mahatma gandhi road'."""
    q = " ".join(q.lower().split())
    for pattern, full in BANGALORE_ABBREVIATIONS.items():
        q = re.sub(pattern, full, q)
    return q


def _geoapify(endpoint: str, query: str, key: str) -> list[Place]:
    resp = httpx.get(
        f"https://api.geoapify.com/v1/geocode/{endpoint}",
        params={"text": query, "filter": f"rect:{WEST},{SOUTH},{EAST},{NORTH}",
                "bias": f"proximity:{CITY_CENTRE[0]},{CITY_CENTRE[1]}",
                "format": "json", "limit": 5, "apiKey": key},
        timeout=10)
    resp.raise_for_status()
    return [Place(name=r.get("formatted") or r.get("name") or query, lat=r["lat"], lon=r["lon"])
            for r in resp.json().get("results", [])]


@lru_cache(maxsize=512)
def _geocode_cached(query: str, key: str) -> tuple[Place, ...]:
    """Each Geoapify call costs a credit (3,000/day free), so repeat searches are cached.
    Autocomplete first (good for partial names); full search as a fallback."""
    places = _geoapify("autocomplete", query, key)
    if not places:
        places = _geoapify("search", f"{query}, Bengaluru", key)
    return tuple(places)


@app.get("/geocode", response_model=list[Place])
def geocode(q: str = Query(min_length=2, max_length=100)):
    key = os.getenv("GEOAPIFY_API_KEY")
    if not key:
        raise HTTPException(503, "Set GEOAPIFY_API_KEY in .env (free key at geoapify.com)")
    try:
        return list(_geocode_cached(expand_query(q), key))
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Geocoding failed: {exc}")


@app.post("/routes/compare", response_model=CompareResponse)
def compare(req: CompareRequest, conn=Depends(get_db)):
    if req.intent is not None:
        intent = req.intent
    elif req.persona is None:
        intent = PERSONA_PRESETS["general"]
    elif req.persona in PERSONA_PRESETS:
        intent = PERSONA_PRESETS[req.persona]
    else:
        raise HTTPException(422, f"Unknown persona '{req.persona}'")

    profile = intent_to_profile(intent)
    departure = req.departure or departure_for(intent)
    try:
        results = evaluate_trip(conn, (req.start.lat, req.start.lon), (req.end.lat, req.end.lon),
                                departure, profile, vehicle=VEHICLE_FOR_MODE[intent.travel_mode])
    except httpx.HTTPStatusError:
        raise HTTPException(404, "No route found between these points")
    except httpx.HTTPError:
        raise HTTPException(503, "Routing engine is not reachable - run: docker compose up -d")
    if not results:
        raise HTTPException(404, "No route found between these points")

    fastest, safest = choose_routes(results)
    routes = [_route_out(i, r, profile.essentials) for i, r in enumerate(results)]
    return CompareResponse(
        fastest_id=results.index(fastest), safest_id=results.index(safest),
        same_route=fastest is safest,
        extra_minutes=round(travel_minutes(safest) - travel_minutes(fastest), 1),
        travel_mode=intent.travel_mode, departure=departure, profile=_profile_out(profile), routes=routes)
