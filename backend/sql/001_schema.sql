CREATE EXTENSION IF NOT EXISTS postgis;
--POINTS OF INTEREST: HOSPITAL, CAFES, LAMPS, CAMERAS, BUS STOPS..
CREATE TABLE IF NOT EXISTS pois(
    osm_type CHAR(1) NOT NULL, --'n' = node, 'w' = way
    osm_id   BIGINT NOT NULL,
    category TEXT NOT NULL,
    subtype  TEXT,
    name     TEXT,
    opening_hours TEXT,
    tags      JSONB,
    geom          GEOMETRY(Point, 4326) NOT NULL,
    PRIMARY KEY (osm_type, osm_id)
);
CREATE INDEX IF NOT EXISTS pois_geom_gix ON pois USING GIST(geom);
CREATE INDEX IF NOT EXISTS pois_catergory_idx ON pois(category);

--Road segments with the attributes the scoring engine needs
CREATE TABLE IF NOT EXISTS roads(
    osm_id BIGINT PRIMARY KEY,
    highway TEXT NOT NULL,
    name TEXT,
    lit TEXT,
    oneway TEXT,
    maxspeed TEXT,
    geom GEOMETRY(LineString, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS roads_geom_gix    ON roads USING GIST (geom);
CREATE INDEX IF NOT EXISTS roads_highway_idx ON roads (highway);