"""Phase 6.8 smoke test: GraphHopper time vs TomTom traffic time for one real route.

    python backend\\scripts\\try_traffic.py

Needs GraphHopper running (docker compose up -d) and TOMTOM_API_KEY in .env.
Uses 1 of your 2,500 free daily TomTom requests. Never prints the key.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routing import get_routes                                    # noqa: E402
from app.sampling import slowdown_factor                              # noqa: E402
from app.traffic import api_key, traffic_slowdown, traffic_time       # noqa: E402

KORAMANGALA = (12.9352, 77.6245)   # (lat, lon)
INDIRANAGAR = (12.9784, 77.6408)

if not api_key():
    sys.exit("TOMTOM_API_KEY is not set in .env")

route = get_routes(KORAMANGALA, INDIRANAGAR, profile="car")[0]
now = datetime.now()
gh_min = route.duration_s / 60
print(f"Route: {route.distance_m / 1000:.1f} km, {len(route.coordinates)} points")
print(f"GraphHopper (no traffic):      {gh_min:5.1f} min")
print(f"Our hour-of-day factor x{slowdown_factor(now):.1f}:  {gh_min * slowdown_factor(now):5.1f} min")

result = traffic_time(route.coordinates, None, route.distance_m)
if result is None:
    sys.exit("TomTom gave no usable answer - check the warning above (key? network?)")
print(f"TomTom with traffic (now):     {result.seconds / 60:5.1f} min "
      f"(traffic delay {result.delay_seconds / 60:.1f} min, TomTom length {result.length_m / 1000:.1f} km)")
print(f"-> slowdown used for this route: x{traffic_slowdown(result, route.duration_s) or 0:.2f}")
