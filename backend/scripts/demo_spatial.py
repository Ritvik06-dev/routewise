"""Phase 4.2 demo: what does each route pass, and what is open at 11 PM?"""
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.db import get_conn
from app.routing import get_routes
from app.sampling import sample_route
from app.spatial import find_pois_along, roads_along

START, END = (12.9250, 77.5938), (13.0358, 77.5970)     # Jayanagar -> Hebbal
DEPARTURE = datetime(2026, 12, 9, 23, 0)

with get_conn() as conn:
    for i, route in enumerate(get_routes(START, END), start=1):
        t0 = time.perf_counter()
        samples = sample_route(route.coordinates, route.duration_s, DEPARTURE)
        pois = find_pois_along(conn, samples)
        roads = roads_along(conn, samples)
        ms = (time.perf_counter() - t0) * 1000

        open_by_cat = Counter(p.category for p in pois if p.is_open)
        closed = sum(not p.is_open for p in pois)
        assumed = sum(p.hours_source == "assumed" for p in pois)
        lit_known = sum(r.lit is not None for r in roads)

        print(f"\nRoute {i}: {route.distance_m / 1000:.1f} km | {len(samples)} samples | "
              f"arrive {samples[-1].eta:%H:%M} | lookups took {ms:.0f} ms")
        print(f"  POIs within 75 m: {len(pois)}  ({closed} closed when passed, "
              f"{assumed} on assumed hours)")
        print(f"  Open/present by category: {dict(open_by_cat.most_common())}")
        print(f"  Road 'lit' tag known at {lit_known}/{len(roads)} points")
