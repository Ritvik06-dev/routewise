"""Phase 4.4: how lit is a point? Satellite night-lights (VIIRS) + road type.

OSM `lit` tags cover <1% of residential roads (docs/data_audit.md), so for most of a
route we estimate lighting from:
  1. VIIRS annual night-time brightness (500 m pixels, 2024) - "is this area lit at night?"
  2. the road type (main roads are more likely to have street lights)

Functions marked TODO(Ritvik) are yours - tests in tests/test_lighting.py.
"""
import math
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NIGHTLIGHTS_PATH = ROOT / "data" / "processed" / "bangalore_nightlights.xyz"

# Thresholds tuned to Bangalore's actual 2024 values (9,180 pixels in our bbox):
#   min 2 | p10 5 | p25 8 | median 17 | p75 43 | p90 58 | p99 78 | max 121
# DARK = 10th percentile (outskirts, farmland), BRIGHT = 90th percentile (urban core).
# Documented assumptions - list them in the README.
DARK_VALUE = 5.0
BRIGHT_VALUE = 60.0
VIIRS_WEIGHT = 0.6      # how much the satellite counts vs the road-type guess
VIIRS_CONFIDENCE = 0.4  # a 500 m pixel says "the area is lit", not "this street is lit"

# Lighting guess from road type alone
LIGHTING_PRIOR_BY_HIGHWAY = {
    "motorway": 0.6, "trunk": 0.8, "primary": 0.8, "secondary": 0.7,
    "tertiary": 0.5, "residential": 0.35, "living_street": 0.35,
    "service": 0.3, "unclassified": 0.3, "footway": 0.3, "path": 0.15, "track": 0.1,
}
DEFAULT_LIGHTING_PRIOR = 0.3


# ===========================================================================
# TODO(Ritvik): the formulas
# ===========================================================================

def brightness_to_prior(value: float, dark: float = DARK_VALUE,
                        bright: float = BRIGHT_VALUE) -> float:
    """0-1 "probably lit" estimate from a VIIRS brightness value, on a LOG scale.

    Night-light brightness is very skewed (a few pixels are 50x brighter than
    ordinary streets), so compare logarithms instead of raw values:

        score = (log(1 + value) - log(1 + dark)) / (log(1 + bright) - log(1 + dark))

    then clamp the result to the range 0..1.
    value <= dark -> 0.0, value >= bright -> 1.0.
    Hint: math.log1p(x) == log(1 + x).
    """
    score = (math.log1p(value) - math.log1p(dark)) / (math.log1p(bright) - math.log1p(dark))
    return max(0.0, min(1.0, score))


def blend_priors(viirs_prior: float | None, road_prior: float,
                 viirs_weight: float = VIIRS_WEIGHT) -> float:
    """Mix the satellite estimate with the road-type guess.

    viirs_prior None (no satellite data here) -> road_prior unchanged.
    Otherwise: viirs_weight * viirs_prior + (1 - viirs_weight) * road_prior
    """
    if viirs_prior is None:
        return road_prior
    return viirs_weight * viirs_prior + (1 - viirs_weight) * road_prior


# ===========================================================================
# Plumbing: load the night-light grid and look up points
# ===========================================================================

class NightLightGrid:
    """A small regular grid of brightness values (pixel centres) read from GDAL's XYZ format."""

    def __init__(self, path: Path):
        rows = []
        for line in path.read_text().splitlines():
            parts = line.replace(",", " ").split()
            if len(parts) != 3:
                continue
            x, y, z = map(float, parts)
            if 0 <= z <= 5000:                    # skip nodata / garbage values
                rows.append((x, y, z))
        if len(rows) < 4:
            raise ValueError(f"{path} has too few valid pixels")

        xs = sorted({r[0] for r in rows})
        ys = sorted({r[1] for r in rows})
        self.x0, self.y0 = xs[0], ys[0]
        self.dx, self.dy = xs[1] - xs[0], ys[1] - ys[0]
        self.values = {self._key(x, y): z for x, y, z in rows}

    def _key(self, lon: float, lat: float) -> tuple[int, int]:
        # nearest pixel centre
        return round((lon - self.x0) / self.dx), round((lat - self.y0) / self.dy)

    def value_at(self, lon: float, lat: float) -> float | None:
        return self.values.get(self._key(lon, lat))


@lru_cache(maxsize=1)
def get_grid() -> NightLightGrid | None:
    """Load once per process. None if the file hasn't been prepared (falls back to road type)."""
    if not NIGHTLIGHTS_PATH.exists():
        print(f"[lighting] {NIGHTLIGHTS_PATH.name} not found - using road type only")
        return None
    return NightLightGrid(NIGHTLIGHTS_PATH)


def lighting_prior(lon: float, lat: float, highway: str | None) -> tuple[float, bool]:
    """Best lighting guess for a point with no `lit` tag. Returns (prior, used_satellite)."""
    road_prior = LIGHTING_PRIOR_BY_HIGHWAY.get(highway, DEFAULT_LIGHTING_PRIOR)
    grid = get_grid()
    value = grid.value_at(lon, lat) if grid else None
    viirs = brightness_to_prior(value) if value is not None else None
    return blend_priors(viirs, road_prior), viirs is not None
