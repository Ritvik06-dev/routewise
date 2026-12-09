"""Phase 4.2 integration tests - need PostGIS running (skipped otherwise)."""
from datetime import datetime

import psycopg
import pytest

from app.sampling import SamplePoint

NIGHT = datetime(2026, 12, 9, 23, 0)


@pytest.fixture(scope="module")
def conn():
    from app.db import get_conn
    try:
        c = get_conn()
    except psycopg.OperationalError:
        pytest.skip("PostGIS not running - start it with: docker compose up -d")
    yield c
    c.close()


def test_finds_a_poi_at_its_own_location(conn):
    from app.spatial import find_pois_along
    osm_id, lon, lat = conn.execute(
        "SELECT osm_id, ST_X(geom), ST_Y(geom) FROM pois WHERE category = 'police' LIMIT 1"
    ).fetchone()

    found = find_pois_along(conn, [SamplePoint(lon, lat, 0.0, NIGHT)])
    match = [p for p in found if p.osm_id == osm_id]

    assert match and match[0].dist_m < 1
    assert match[0].is_open and match[0].hours_source == "assumed"   # police: assumed 24/7


def test_nothing_found_far_outside_bangalore(conn):
    from app.spatial import find_pois_along
    arabian_sea = SamplePoint(74.0, 10.0, 0.0, NIGHT)
    assert find_pois_along(conn, [arabian_sea]) == []


def test_roads_returns_one_entry_per_sample(conn):
    from app.spatial import roads_along
    samples = [SamplePoint(77.6245, 12.9352, 0.0, NIGHT),   # Koramangala
               SamplePoint(74.0, 10.0, 50.0, NIGHT)]        # sea - no road
    roads = roads_along(conn, samples)
    assert len(roads) == 2
    assert roads[1].highway is None
