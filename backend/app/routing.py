"""Phase 3: thin client around our self-hosted GraphHopper server."""
import math
from dataclasses import dataclass, field

import httpx

GRAPHHOPPER_URL = "http://localhost:8989"
MAIN_ROAD_CLASSES = {"motorway","trunk","primary","secondary"}

@dataclass
class Route:
    distance_m: float
    duration_s: float
    coordinates: list[tuple[float,float]] #[(lon, lat),..]
    road_class_spans: list[tuple[int,int,str]] = field(default_factory=list)

    @property
    def main_road_share(self) -> float:
        """Fraction of the route's length that is on main roadds(0-1)."""
        main = total = 0.0
        for start, end ,road_class in self.road_class_spans:
            seg = path_length_m(self.coordinates[start:end+1])
            total += seg
            if road_class in MAIN_ROAD_CLASSES:
                main += seg
        return main/total if total else 0.0

def haversine_m(a,b) -> float:
    """Distance in metres between two(lon,lat) points."""
    lon1,lat1,lon2,lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2-lat1)/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2-lon1)/2)**2)
    return 2*6_371_000 * math.asin(math.sqrt(h))

def path_length_m(coords) -> float:
    return sum(haversine_m(coords[i], coords[i+1]) for i in range(len(coords)-1))

def get_routes(start, end, profile="car", max_paths=3)-> list[Route]:
    """Start/end are (lat,lon). GraphHopper wants [lon,lat] - easy to mix up!"""
    body = {
        "points": [[start[1], start[0]], [end[1], end[0]]],
        "profile": profile,
        "points_encoded": False,          # plain coordinates instead of a compressed string
        "instructions": False,
        "details": ["road_class"],
        "algorithm": "alternative_route",
        "alternative_route.max_paths": max_paths,
    }
    resp = httpx.post(f"{GRAPHHOPPER_URL}/route", json=body, timeout=30)
    resp.raise_for_status()

    routes = []
    for path in resp.json()["paths"]:
        routes.append(Route(
            distance_m=path["distance"],
            duration_s=path["time"] / 1000,
            coordinates=[tuple(c) for c in path["points"]["coordinates"]],
            road_class_spans=[tuple(s) for s in path["details"]["road_class"]],
        ))
    return routes