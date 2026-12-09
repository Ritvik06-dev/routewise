"""Phase 4.3 demo: Fastest vs Safest for a night delivery rider vs an afternoon trip."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.db import get_conn
from app.engine import evaluate_trip, pick_fastest_and_safest
from app.scoring import ScoringProfile

START, END = (12.9250, 77.5938), (13.0358, 77.5970)     # Jayanagar -> Hebbal
RIDER = ScoringProfile(essentials=["fuel", "repair"])

with get_conn() as conn:
    for label, departure in [("11 PM", datetime(2026, 12, 9, 23, 0)),
                             ("2 PM", datetime(2026, 12, 9, 14, 0))]:
        print(f"\n===== Jayanagar -> Hebbal, delivery rider, departing {label} =====")
        results = evaluate_trip(conn, START, END, departure, RIDER)
        for i, r in enumerate(results, start=1):
            s = r.score
            print(f"\nRoute {i}: {r.route.distance_m / 1000:.1f} km, "
                  f"~{(r.samples[-1].eta - departure).total_seconds() / 60:.0f} min | SCORE {s.total:.0f}/100 "
                  f"(confidence {s.confidence:.0f}%)")
            for f in s.factors:
                print(f"   {f.name:<13} {f.score:4.2f} x {f.weight:4.2f} = "
                      f"{f.contribution:5.1f} pts  [conf {f.confidence:.0%}]  {f.detail}")

        fastest, safest = pick_fastest_and_safest(results)
        print(f"\nFastest: route {results.index(fastest) + 1} "
              f"(score {fastest.score.total:.0f}) | Safest: route "
              f"{results.index(safest) + 1} (score {safest.score.total:.0f})")
