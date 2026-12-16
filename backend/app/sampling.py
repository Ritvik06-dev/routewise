"""Phase 4.1: turn a route line into evenly spaced points with an estimated arrival time."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.routing import haversine_m, path_length_m

STEP_M = 50.0

@dataclass
class SamplePoint:
    lon: float
    lat: float
    dist_m: float
    eta: datetime

def slowdown_factor(depature: datetime) -> float:
    """GraphHopper assumes empty roads; Bangalore doesn't have those.
    ASSUMPTION - tune later and document in the README."""
    h = depature.hour
    if h>=22 or h<6:
        return 1.2
    if 8<=h<11 or 17<=h<21:
        return 1.5
    return 1.3

def sample_route(coords: list[tuple[float, float]], duration_s: float,
                 departure: datetime, step_m: float = STEP_M,
                 slowdown: float | None = None) -> list[SamplePoint]:
    """Walk along the route and drop a point every `step_m` metres."""
    total = path_length_m(coords)
    # traffic slows cars and two-wheelers; walkers and cyclists pass slowdown=1.0
    travel_s = duration_s * (slowdown if slowdown is not None else slowdown_factor(departure))

    if total == 0:
        lon, lat = coords[0]
        return[SamplePoint(lon, lat, 0.0, departure)]

    def eta_at(dist: float) -> datetime:
        #assume constant speed along the route (good enough for opening-hours checks)
        return departure + timedelta(seconds=travel_s*dist/total)

    samples: list[SamplePoint] = []
    next_mark = 0.0  # where the next sample should go
    walked = 0.0 # distance covered before the current segment

    for a,b in zip(coords, coords[1:]):
        seg = haversine_m(a,b)
        #a long segment can contain several sample marks
        while seg>0 and next_mark <= walked + seg:
            t = (next_mark - walked)/seg
            lon = a[0] + t * (b[0] - a[0])
            lat = a[1] + t * (b[1] - a[1])
            samples.append(SamplePoint(lon,lat, next_mark, eta_at(next_mark)))
            next_mark += step_m
        walked += seg

    #always finish exactly at the destination
    if total - samples[-1].dist_m>1.0:
        lon, lat = coords[-1]
        samples.append(SamplePoint(lon,lat, total, eta_at(total)))
    return samples