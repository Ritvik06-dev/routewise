"""Phase 3 smoke test: real routes across Banglore."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1])) #lets us import app/
from app.routing import get_routes

TRIPS = {
    "Koramangala -> Indiranagar": ((12.9352, 77.6245), (12.9784, 77.6408)),
    "MG Road -> Whitefield":      ((12.9756, 77.6050), (12.9698, 77.7500)),
    "Jayanagar -> Hebbal":        ((12.9250, 77.5938), (13.0358, 77.5970)),
}

for name, (start,end) in TRIPS.items():
    print(f"\n{name}")
    for i, r in enumerate(get_routes(start, end), start=1):
        print(f"  Route {i}: {r.distance_m / 1000:5.1f} km | "
              f"{r.duration_s / 60:4.0f} min | "
              f"main roads {r.main_road_share:4.0%} | "
              f"{len(r.coordinates)} points")

        