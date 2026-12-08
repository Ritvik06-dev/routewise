"""Phase 2: how good is OSM data for Bangalore? Shapes our scoring weights."""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

POI_QUERY = """
SELECT category,
       COUNT(*)                                            AS total,
       COUNT(opening_hours)                                AS with_hours,
       ROUND(100.0 * COUNT(opening_hours) / COUNT(*), 1)   AS pct_hours
FROM pois
GROUP BY category
ORDER BY total DESC
"""

ROAD_QUERY = """
WITH r AS (
    SELECT highway, lit, ST_Length(geom::geography)::numeric AS m
    FROM roads
)
SELECT highway,
       ROUND(SUM(m) / 1000)                                                  AS km,
       ROUND(100 * SUM(m) FILTER (WHERE lit IS NOT NULL) / SUM(m), 1)        AS pct_lit_tagged,
       ROUND(100 * SUM(m) FILTER (WHERE lit = 'yes') / SUM(m), 1)            AS pct_lit_yes
FROM r
GROUP BY highway
ORDER BY km DESC
LIMIT 12
"""


def main():
    with psycopg.connect(
        host="localhost",
        port=os.getenv("POSTGRES_PORT", "5433"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
    ) as conn:
        print("\nPOI COVERAGE")
        print(f"{'category':<14}{'total':>8}{'w/ hours':>10}{'% hours':>9}")
        for cat, total, hours, pct in conn.execute(POI_QUERY):
            print(f"{cat:<14}{total:>8,}{hours:>10,}{pct:>8}%")

        print("\nROAD LIGHTING COVERAGE")
        print(f"{'highway':<16}{'km':>8}{'% lit tagged':>14}{'% lit=yes':>11}")
        for hw, km, tagged, yes in conn.execute(ROAD_QUERY):
            print(f"{hw:<16}{km:>8,}{tagged or 0:>13}%{yes or 0:>10}%")


if __name__ == "__main__":
    main()