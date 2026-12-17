"""Phase 4.3: one call from (start, end, departure time) to scored route alternatives."""
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

import httpx
import psycopg

from app.routing import Route, get_routes
from app.safety_routing import MIN_STRENGTH, safety_custom_model, safety_strength
from app.sampling import SamplePoint, sample_route
from app.scoring import RouteScore, ScoringProfile, score_route
from app.spatial import NearbyPOI, find_pois_along, roads_along
from app.traffic import cached_traffic_time, departure_bucket, pace_slowdown, traffic_slowdown


@dataclass
class ScoredRoute:
    route: Route
    score: RouteScore
    pois: list[NearbyPOI]          # for the map pins
    samples: list[SamplePoint]
    # "traffic"      = TomTom timed our exact route
    # "traffic_area" = TomTom's pace on its own A->B route, applied to ours (fallback)
    # "estimated"    = no TomTom: our hour-of-day factor
    timing: str = "estimated"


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
    routes = candidate_routes(start, end, profile, vehicle)
    slowdowns = (_traffic_slowdowns(routes, departure) if vehicle == "car"
                 else [(None, "estimated")] * len(routes))
    results = []
    for route, (traffic, timing) in zip(routes, slowdowns):
        # Phase 6.8: TomTom's traffic when we have it; otherwise cars use the hour-of-day
        # factor (slowdown=None) and walking/cycling times are realistic (1.0)
        slowdown = traffic if traffic is not None else (None if vehicle == "car" else 1.0)
        samples = sample_route(route.coordinates, route.duration_s, departure,
                               slowdown=slowdown)
        pois = find_pois_along(conn, samples)
        roads = roads_along(conn, samples)
        score = score_route(route, samples, pois, roads, profile)
        results.append(ScoredRoute(route, score, pois, samples, timing))
    return results


def _traffic_slowdowns(routes: list[Route], departure: datetime) -> list[tuple[float | None, str]]:
    """(slowdown, timing) per route. One TomTom request per route, in parallel; if TomTom
    can't rebuild a route, fall back to its pace on its own route between the same points."""
    if not routes:
        return []
    bucket = departure_bucket(departure)

    def exact(route: Route) -> float | None:
        return traffic_slowdown(
            cached_traffic_time(tuple(route.coordinates), bucket, route.distance_m),
            route.duration_s)

    with ThreadPoolExecutor(max_workers=min(4, len(routes))) as pool:
        exacts = list(pool.map(exact, routes))

    # Fallback, asked ONCE per trip (all candidates share start and end), and only if needed
    area_result = None
    if any(s is None for s in exacts):
        ends = (routes[0].coordinates[0], routes[0].coordinates[-1])
        area_result = cached_traffic_time(ends, bucket, 0.0, reconstruct=False)

    out = []
    for route, slowdown in zip(routes, exacts):
        if slowdown is not None:
            out.append((slowdown, "traffic"))
            continue
        area = pace_slowdown(area_result, route.duration_s, route.distance_m)
        out.append((area, "traffic_area") if area is not None else (None, "estimated"))
    return out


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
