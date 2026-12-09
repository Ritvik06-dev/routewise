"""Phase 4.3: one call from (start, end, departure time) to scored route alternatives."""
from dataclasses import dataclass
from datetime import datetime

import psycopg

from app.routing import Route, get_routes
from app.sampling import SamplePoint, sample_route
from app.scoring import RouteScore, ScoringProfile, score_route
from app.spatial import NearbyPOI, find_pois_along, roads_along


@dataclass
class ScoredRoute:
    route: Route
    score: RouteScore
    pois: list[NearbyPOI]          # for the map pins
    samples: list[SamplePoint]


def evaluate_trip(conn: psycopg.Connection, start: tuple[float, float],
                  end: tuple[float, float], departure: datetime,
                  profile: ScoringProfile | None = None,
                  vehicle: str = "car") -> list[ScoredRoute]:
    """start/end are (lat, lon). Returns every GraphHopper alternative, scored."""
    results = []
    for route in get_routes(start, end, profile=vehicle):
        samples = sample_route(route.coordinates, route.duration_s, departure)
        pois = find_pois_along(conn, samples)
        roads = roads_along(conn, samples)
        score = score_route(route, samples, pois, roads, profile)
        results.append(ScoredRoute(route, score, pois, samples))
    return results


def pick_fastest_and_safest(results: list[ScoredRoute]) -> tuple[ScoredRoute, ScoredRoute]:
    fastest = min(results, key=lambda r: r.route.duration_s)
    safest = max(results, key=lambda r: r.score.total)
    return fastest, safest
