"""Phase 2: load Bangalore POIs and roads from OSM into PostGIS."""
import os
import time
from pathlib import Path

import osmium
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]
PBF_PATH = ROOT / "data" / "processed" / "bangalore.osm.pbf"
SCHEMA_PATH = ROOT / "backend" / "sql" / "001_schema.sql"
BATCH_SIZE = 5000

load_dotenv(ROOT / ".env")

# Highway values that are not drivable/walkable road segments
SKIP_HIGHWAYS = {
    "proposed", "construction", "abandoned", "platform",
    "raceway", "bus_stop", "street_lamp",
}

POI_SQL = """
INSERT INTO pois (osm_type, osm_id, category, subtype, name, opening_hours, tags, geom)
VALUES (%s, %s, %s, %s, %s, %s, %s,
        ST_Centroid(ST_GeomFromWKB(decode(%s, 'hex'), 4326)))
ON CONFLICT DO NOTHING
"""

ROAD_SQL = """
INSERT INTO roads (osm_id, highway, name, lit, oneway, maxspeed, geom)
VALUES (%s, %s, %s, %s, %s, %s, ST_GeomFromWKB(decode(%s, 'hex'), 4326))
ON CONFLICT DO NOTHING
"""


def get_conn():
    return psycopg.connect(
        host="localhost",
        port=os.getenv("POSTGRES_PORT", "5433"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
    )


def categorize(tags):
    """Map raw OSM tags to (category, subtype), or None if we don't care."""
    amenity = tags.get("amenity")
    shop = tags.get("shop")
    highway = tags.get("highway")
    railway = tags.get("railway")

    if amenity in ("hospital", "clinic", "doctors"):
        return "medical", amenity
    if amenity == "pharmacy" or tags.get("healthcare") == "pharmacy":
        return "pharmacy", "pharmacy"
    if amenity == "police":
        return "police", "police"
    if amenity == "fuel":
        return "fuel", "fuel"
    if amenity == "charging_station":
        return "ev_charging", "charging_station"
    if amenity in ("cafe", "restaurant", "fast_food"):
        return "food", amenity
    if amenity == "atm":
        return "atm", "atm"
    if shop in ("car_repair", "motorcycle_repair", "tyres"):
        return "repair", shop
    if shop in ("convenience", "supermarket", "kiosk"):
        return "shop", shop
    if highway == "bus_stop":
        return "transit", "bus_stop"
    if railway == "station":
        kind = "metro" if tags.get("station") == "subway" else "rail"
        return "transit", kind
    if highway == "street_lamp":
        return "lighting", "street_lamp"
    if tags.get("man_made") == "surveillance":
        return "surveillance", tags.get("surveillance:type", "camera")
    return None


class OSMLoader(osmium.SimpleHandler):
    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.wkb = osmium.geom.WKBFactory()
        self.poi_rows = []
        self.road_rows = []
        self.counts = {"pois": 0, "roads": 0, "geom_errors": 0}

    # ---- called once per node -------------------------------------------
    def node(self, n):
        if len(n.tags) == 0:          # ~95% of nodes are just road shape points
            return
        tags = {t.k: t.v for t in n.tags}
        match = categorize(tags)
        if match:
            self.add_poi("n", n.id, match, tags, self.wkb.create_point(n))

    # ---- called once per way --------------------------------------------
    def way(self, w):
        if len(w.tags) == 0:
            return
        tags = {t.k: t.v for t in w.tags}
        match = categorize(tags)
        highway = tags.get("highway")
        is_road = highway is not None and highway not in SKIP_HIGHWAYS
        if not match and not is_road:
            return

        try:
            geom = self.wkb.create_linestring(w)
        except (osmium.InvalidLocationError, RuntimeError):
            self.counts["geom_errors"] += 1
            return

        if match:   # e.g. a hospital drawn as a building outline -> use its centre
            self.add_poi("w", w.id, match, tags, geom)
        if is_road:
            self.road_rows.append((
                w.id, highway, tags.get("name"), tags.get("lit"),
                tags.get("oneway"), tags.get("maxspeed"), geom,
            ))
            if len(self.road_rows) >= BATCH_SIZE:
                self.flush_roads()

    # ---- batching helpers -------------------------------------------------
    def add_poi(self, osm_type, osm_id, match, tags, geom):
        category, subtype = match
        self.poi_rows.append((
            osm_type, osm_id, category, subtype, tags.get("name"),
            tags.get("opening_hours"), Jsonb(tags), geom,
        ))
        if len(self.poi_rows) >= BATCH_SIZE:
            self.flush_pois()

    def flush_pois(self):
        if self.poi_rows:
            with self.conn.cursor() as cur:
                cur.executemany(POI_SQL, self.poi_rows)
            self.counts["pois"] += len(self.poi_rows)
            self.poi_rows = []

    def flush_roads(self):
        if self.road_rows:
            with self.conn.cursor() as cur:
                cur.executemany(ROAD_SQL, self.road_rows)
            self.counts["roads"] += len(self.road_rows)
            self.road_rows = []
            print(f"  ...{self.counts['roads']:,} roads loaded", end="\r")


def main():
    if not PBF_PATH.exists():
        raise SystemExit(f"Missing {PBF_PATH} - run the Phase 1 extract first.")

    start = time.time()
    with get_conn() as conn:
        print("Creating schema...")
        conn.execute(SCHEMA_PATH.read_text())
        conn.execute("TRUNCATE pois, roads")

        print(f"Reading {PBF_PATH.name} (this takes a minute or two)...")
        loader = OSMLoader(conn)
        # locations=True keeps node coordinates in memory so ways get geometry
        loader.apply_file(str(PBF_PATH), locations=True, idx="flex_mem")
        loader.flush_pois()
        loader.flush_roads()
        conn.commit()

    c = loader.counts
    print(f"\nDone in {time.time() - start:.0f}s: "
          f"{c['pois']:,} POIs, {c['roads']:,} roads, {c['geom_errors']} geometry errors")


if __name__ == "__main__":
    main()