"""Phase 4.2: what is near each sampled point of a route? One SQL query per question."""
from dataclasses import dataclass

import psycopg

from app.hours import is_open
from app.sampling import SamplePoint

POI_RADIUS_M = 75        # a place counts as "on the route" within 75 m
ROAD_SNAP_M = 25         # max distance to snap a sample point onto an OSM road
DEG_PER_M = 1 / 100_000  # generous metres->degrees conversion (1 degree is ~108-111 km here)


@dataclass
class NearbyPOI:
    osm_id: int
    category: str
    subtype: str | None
    name: str | None
    lon: float
    lat: float
    sample_idx: int       # which sample point it is closest to
    along_m: float        # how far along the route that is
    dist_m: float         # distance from the route
    is_open: bool         # open at the moment we pass it?
    hours_source: str     # 'osm' | 'assumed' | 'always'
    opening_hours: str | None = None   # raw OSM text, for "open till ..." (Phase 6.7)


@dataclass
class RoadInfo:
    highway: str | None   # None = couldn't snap to a road
    lit: str | None       # 'yes' / 'no' / None (unknown)


# Turns three Python lists into a temporary table of points inside the query
_SAMPLES_CTE = """
WITH s AS (
    SELECT idx, ST_SetSRID(ST_MakePoint(lon, lat), 4326) AS geom
    FROM unnest(%(idx)s::int[], %(lon)s::float8[], %(lat)s::float8[]) AS t(idx, lon, lat)
)
"""

POI_SQL = _SAMPLES_CTE + """
SELECT DISTINCT ON (p.osm_type, p.osm_id)
       p.osm_id, p.category, p.subtype, p.name, p.opening_hours,
       ST_X(p.geom), ST_Y(p.geom), s.idx,
       ST_Distance(p.geom::geography, s.geom::geography) AS dist_m
FROM s
JOIN pois p
  ON ST_DWithin(p.geom, s.geom, %(deg)s)                              -- fast: uses the GIST index
 AND ST_DWithin(p.geom::geography, s.geom::geography, %(radius)s)     -- exact: true metres
ORDER BY p.osm_type, p.osm_id, dist_m
"""

ROAD_SQL = _SAMPLES_CTE + """
SELECT s.idx, r.highway, r.lit
FROM s
LEFT JOIN LATERAL (
    SELECT highway, lit
    FROM roads
    WHERE ST_DWithin(roads.geom, s.geom, %(deg)s)
    ORDER BY roads.geom <-> s.geom        -- <-> = nearest first, uses the GIST index
    LIMIT 1
) r ON TRUE
ORDER BY s.idx
"""


def _params(samples: list[SamplePoint], deg: float, radius: float | None = None) -> dict:
    return {
        "idx": list(range(len(samples))),
        "lon": [s.lon for s in samples],
        "lat": [s.lat for s in samples],
        "deg": deg,
        "radius": radius,
    }


def find_pois_along(conn: psycopg.Connection, samples: list[SamplePoint],
                    radius_m: float = POI_RADIUS_M) -> list[NearbyPOI]:
    """Every POI within radius_m of the route, each attached to its nearest sample point,
    with its open/closed state at the time the traveller reaches that point."""
    rows = conn.execute(POI_SQL, _params(samples, radius_m * DEG_PER_M, radius_m)).fetchall()

    pois = []
    for osm_id, category, subtype, name, hours, lon, lat, idx, dist_m in rows:
        sample = samples[idx]
        open_now, source = is_open(category, subtype, hours, sample.eta)
        pois.append(NearbyPOI(osm_id, category, subtype, name, lon, lat,
                              idx, sample.dist_m, dist_m, open_now, source, hours))
    pois.sort(key=lambda p: p.along_m)
    return pois


def roads_along(conn: psycopg.Connection, samples: list[SamplePoint]) -> list[RoadInfo]:
    """The nearest OSM road (and its lit tag) for every sample point, in order."""
    rows = conn.execute(ROAD_SQL, _params(samples, ROAD_SNAP_M * DEG_PER_M)).fetchall()
    return [RoadInfo(highway, lit) for _, highway, lit in rows]
