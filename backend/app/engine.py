"""Phase 4.3: one call from (start, end, departure time) to scored route alternatives."""
import logging
from dataclasses import dataclass
from datetime import datetime

import httpx
import psycopg

from app.routing import Route, get_routes
from app.safety_routing import MIN_STRENGTH, safety_custom_model, safety_strength
from app.sampling import SamplePoint, sample_route
from app.scoring import RouteScore, ScoringProfile, score_route
from app.spatial import NearbyPOI, find_pois_along, roads_along


@dataclass
class ScoredRoute:
    route: Route
    score: RouteScore
    pois: list[NearbyPOI]          # for the map pins
    samples: list[SamplePoint]


log = logging.getLogger("routewise.engine")
SAME_ROUTE_TOLERANCE = 0.01    # routes within 1% distance AND duration count as duplicates


def is_same_route(a: Route, b: Route) -> bool:
    return (abs(a.distance_m - b.distance_m) <= SAME_ROUTE_TOLERANCE * max(a.distance_m, 1)
            and abs(a.duration_s - b.duration_s) <= SAME_ROUTE_TOLERANCE * max(a.duration_s, 1))


def candidate_routes(start: tuple[float, float], end: tuple[float, float],
                     profile: ScoringProfile, vehicle: str) -> list[Route]:
    """GraphHopper's own alternatives + (Phase 7) routes from our safety-biased search."""
    routes = get_routes(start, end, profile=vehicle)
    strength = safety_strength(profile)
    if strength < MIN_STRENGTH:
        return routes
    try:
        biased = get_routes(start, end, profile=vehicle, max_paths=2,
                            custom_model=safety_custom_model(strength), origin="safety_search")
    except httpx.HTTPError as exc:          # never let the extra search break the request
        log.warning("safety search failed, using default routes only: %s", exc)
        return routes
    for route in biased:
        if not any(is_same_route(route, r) for r in routes):
            routes.append(route)
    return routes


def evaluate_trip(conn: psycopg.Connection, start: tuple[float, float],
                  end: tuple[float, float], departure: datetime,
                  profile: ScoringProfile | None = None,
                  vehicle: str = "car") -> list[ScoredRoute]:
    """start/end are (lat, lon). Returns every candidate route, scored."""
    profile = profile or ScoringProfile()
    # traffic slowdown only applies to motor vehicles; walking/cycling times are realistic
    slowdown = None if vehicle == "car" else 1.0
    results = []
    for route in candidate_routes(start, end, profile, vehicle):
        samples = sample_route(route.coordinates, route.duration_s, departure,
                               slowdown=slowdown)
        pois = find_pois_along(conn, samples)
        roads = roads_along(conn, samples)
        score = score_route(route, samples, pois, roads, profile)
        results.append(ScoredRoute(route, score, pois, samples))
    return results


def pick_fastest_and_safest(results: list[ScoredRoute]) -> tuple[ScoredRoute, ScoredRoute]:
    fastest = min(results, key=lambda r: r.route.duration_s)
    safest = max(results, key=lambda r: r.score.total)
    return fastest, safest


# ===========================================================================
# Phase 5.3: which routes do we show as "Fastest" and "Safest"?
# ===========================================================================
MAX_DETOUR_RATIO = 1.3   # a "safest" route may take at most 30% longer than the fastest


def travel_minutes(r: ScoredRoute) -> float:
    """Estimated door-to-door minutes (includes the city slowdown factor)."""
    return (r.samples[-1].eta - r.samples[0].eta).total_seconds() / 60


def choose_routes(results: list[ScoredRoute],
                  max_detour_ratio: float = MAX_DETOUR_RATIO) -> tuple[ScoredRoute, ScoredRoute]:
    """Return (fastest, safest). Tests in tests/test_engine.py

    1. results empty -> raise ValueError("no routes")
    2. fastest = the route with the smallest travel_minutes(r)
    3. candidates = routes whose travel_minutes(r) <= travel_minutes(fastest) * max_detour_ratio
       (nobody wants a "safe" route that takes twice as long)
    4. safest = the candidate with the highest r.score.total;
       if two are tied on score, prefer the quicker one
    5. return fastest, safest   (they may be the same route - that's fine)

    Hint: min()/max() accept key=lambda r: ...; a tuple key like (score, -minutes)
    breaks ties.
    """
    if not results:
        raise ValueError("no routes")
    fastest = min(results, key=travel_minutes)
    limit = travel_minutes(fastest) * max_detour_ratio
    candidates = [r for r in results if travel_minutes(r) <= limit]
    safest = max(candidates, key=lambda r: (r.score.total, -travel_minutes(r)))
    return fastest, safest
