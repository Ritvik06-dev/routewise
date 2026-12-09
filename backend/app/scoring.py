"""Phase 4.3: turn what a route passes into an explainable 0-100 safety score.

Functions marked TODO(Ritvik) are the formulas - yours to implement.
Their tests are in tests/test_scoring.py: run `pytest backend -v` until they pass.
Everything else here (gathering inputs, confidence, breakdown) is plumbing.
"""
import math
from dataclasses import dataclass, field

from app.lighting import VIIRS_CONFIDENCE, lighting_prior
from app.routing import Route
from app.sampling import SamplePoint
from app.spatial import NearbyPOI, RoadInfo

# ---------------------------------------------------------------------------
# Configuration - documented assumptions (list these in the README)
# ---------------------------------------------------------------------------
# Places that make a street feel "alive". Lamps/cameras/transit have their own factors.
ACTIVITY_CATEGORIES = {"food", "shop", "fuel", "pharmacy", "medical",
                       "police", "atm", "repair", "ev_charging"}

COVERAGE_WINDOW_M = 200.0          # "is something open in every 200 m of the route?"
GAP_CAP_M = 3000.0                 # 3 km with nothing open => dark_gap scores 0
                                   # (1 km was too harsh: every 16 km Bangalore route scored 0)
SURVEILLANCE_TARGET_PER_KM = 5.0   # 5 mapped cameras per km => full marks
TRANSIT_TARGET_PER_KM = 3.0        # 3 stops in service per km => full marks

# Lighting priors (road type + satellite night-lights) live in app/lighting.py

# How much each kind of evidence is trusted (feeds the confidence score)
HOURS_TRUST = {"osm": 1.0, "always": 1.0, "assumed": 0.5}
SURVEILLANCE_CONFIDENCE = 0.5      # OSM CCTV mapping is patchy: absence proves little
TRANSIT_CONFIDENCE = 0.9           # bus stops are well mapped in Bangalore


@dataclass
class ScoringProfile:
    """What 'safe' means for one user. Phase 5's intent parser will fill this in."""
    weights: dict[str, float] = field(default_factory=lambda: {
        "main_road": 0.25, "open_places": 0.20, "dark_gap": 0.15, "lighting": 0.15,
        "surveillance": 0.10, "essentials": 0.10, "transit": 0.05,
    })
    activity_categories: set[str] = field(default_factory=lambda: set(ACTIVITY_CATEGORIES))
    essentials: list[str] = field(default_factory=list)      # e.g. ["fuel", "repair"]


@dataclass
class Factor:
    name: str
    score: float          # 0-1
    weight: float         # normalized: all factor weights sum to 1
    contribution: float   # points (out of 100) this factor adds to the total
    confidence: float     # 0-1: how much real data backs this factor
    detail: str           # plain-English explanation for the UI


@dataclass
class RouteScore:
    total: float          # 0-100
    confidence: float     # 0-100
    factors: list[Factor]
    stats: dict


# ===========================================================================
# TODO(Ritvik): the formulas. Each one is small, pure maths: no database, no I/O.
# ===========================================================================

def coverage_score(positions_m: list[float], route_length_m: float,
                   window_m: float = COVERAGE_WINDOW_M) -> float:
    """0-1: fraction of the route's windows that contain at least one active place.

    - Split the route into ceil(route_length_m / window_m) windows of window_m metres.
    - A place at position p (metres from the start) falls in window floor(p / window_m);
      a place exactly at the end belongs to the LAST window, not a new one.
    - Return covered_windows / total_windows.
    - No places, or a zero-length route -> 0.0.

    This is what makes 10 evenly spread places beat 20 clustered ones.
    Hint: a `set` of window indices counts each window once. `math.ceil` / `math.floor`.
    """
    if route_length_m <= 0 or not positions_m:
        return 0.0

    n = math.ceil(route_length_m / window_m)
    covered = {min(math.floor(p / window_m), n - 1) for p in positions_m}
    return len(covered) / n


def longest_gap_m(positions_m: list[float], route_length_m: float) -> float:
    """Longest stretch (metres) with no active place.

    Include the stretch from the START to the first place and from the last place
    to the END. Input may be unsorted. No places -> the whole route length.

    Hint: sort, then put 0 at the front and route_length_m at the back, and look at
    the differences between neighbours.
    """
    points = [0.0] + sorted(positions_m) + [route_length_m]
    gaps = [points[i + 1] - points[i] for i in range(len(points) - 1)]
    return max(gaps)


def gap_score(gap_m: float, cap_m: float = GAP_CAP_M) -> float:
    """0-1: 1.0 for no gap, falling in a straight line to 0.0 at cap_m (or longer).

    e.g. cap 1000: gap 0 -> 1.0, gap 500 -> 0.5, gap 1000 -> 0.0, gap 5000 -> 0.0
    """
    return max(0.0, 1 - gap_m / cap_m)


def lighting_score(points: list[tuple[str | None, float]]) -> tuple[float, float]:
    """Lighting along the route. `points` has one (lit_tag, prior) pair per sample point.

    Value of each point:
      lit_tag "no" or "disused"  -> 0.0   (known dark)
      lit_tag "limited"          -> 0.5   (known, partly lit)
      any other non-empty tag    -> 1.0   (known lit: "yes", "24/7", "automatic", ...)
      lit_tag None               -> prior (unknown: use the road-type guess)

    Return (average value, known_fraction) where known_fraction = share of points that
    had a real tag (not None). Empty list -> (0.5, 0.0): neutral and fully unknown.
    """
    if not points:
        return 0.5, 0.0

    values = []
    known = 0
    for lit_tag, prior in points:
        if lit_tag is None:                     # unknown
            values.append(prior)
            continue
        known += 1
        if lit_tag in {"no", "disused"}:        # known dark
            values.append(0.0)
        elif lit_tag == "limited":              # known, partly lit
            values.append(0.5)
        else:                                   # known lit
            values.append(1.0)

    return sum(values) / len(values), known / len(points)


def density_score(count: int, length_m: float, target_per_km: float,
                  floor: float = 0.0) -> float:
    """0-1 score for "how many X per km", saturating at the target.

        per_km = count / (length_m / 1000)
        score  = floor + (1 - floor) * min(per_km / target_per_km, 1)

    `floor` lets absence be neutral instead of bad (used for CCTV, where OSM is patchy).
    Zero-length route -> floor.
    """
    if length_m <= 0:
        return floor

    per_km = count / (length_m / 1000)
    return floor + (1 - floor) * min(per_km / target_per_km, 1)


def weighted_total(scores: dict[str, float], weights: dict[str, float]) -> float:
    """Combine 0-1 factor scores into a 0-100 total.

    - Use only factors that appear in BOTH dicts and have a weight > 0.
    - Normalize those weights so they sum to 1, then total = sum(score * w) * 100.
    - If no usable weights -> 0.0.

    e.g. scores {a: 1.0, b: 0.0}, weights {a: 3, b: 1} -> 75.0
    """
    usable = {k: w for k, w in weights.items() if k in scores and w > 0}
    w_sum = sum(usable.values())
    if w_sum == 0:
        return 0.0

    return sum(scores[k] * w for k, w in usable.items()) / w_sum * 100


# ===========================================================================
# Plumbing: gather inputs, call the formulas, build the explanation
# ===========================================================================

def _hours_confidence(pois: list[NearbyPOI]) -> float:
    """Average trust in the opening hours of the places we counted (0.5 if none)."""
    if not pois:
        return 0.5
    return sum(HOURS_TRUST.get(p.hours_source, 0.5) for p in pois) / len(pois)


def score_route(route: Route, samples: list[SamplePoint], pois: list[NearbyPOI],
                roads: list[RoadInfo], profile: ScoringProfile | None = None) -> RouteScore:
    profile = profile or ScoringProfile()
    length_m = samples[-1].dist_m if samples else 0.0

    active = [p for p in pois if p.is_open and p.category in profile.activity_categories]
    positions = [p.along_m for p in active]
    cameras = [p for p in pois if p.category == "surveillance"]
    transit = [p for p in pois if p.category == "transit" and p.is_open]
    open_categories = {p.category for p in pois if p.is_open}

    gap = longest_gap_m(positions, length_m)
    # one (prior, used_satellite) per sample point; roads[i] belongs to samples[i]
    priors = [lighting_prior(s.lon, s.lat, r.highway) for s, r in zip(samples, roads)]
    lighting, lit_known = lighting_score([(r.lit, p) for r, (p, _) in zip(roads, priors)])
    viirs_share = sum(used for _, used in priors) / len(priors) if priors else 0.0
    # real tags are fully trusted; satellite-filled points count partly
    lighting_conf = lit_known + (1 - lit_known) * VIIRS_CONFIDENCE * viirs_share
    hours_conf = _hours_confidence(active)

    if profile.essentials:
        found = [c for c in profile.essentials if c in open_categories]
        essentials = len(found) / len(profile.essentials)
        missing = [c for c in profile.essentials if c not in found]
        essentials_detail = (f"open on the way: {', '.join(found) or 'none'}"
                             + (f" | missing: {', '.join(missing)}" if missing else ""))
        essentials_conf = hours_conf
    else:
        essentials, essentials_detail, essentials_conf = 1.0, "no specific places requested", 1.0

    # name -> (score 0-1, confidence 0-1, explanation)
    raw = {
        "main_road": (route.main_road_share, 1.0,
                      f"{route.main_road_share:.0%} of the distance on main roads"),
        "open_places": (coverage_score(positions, length_m), hours_conf,
                        f"{len(active)} places open when you pass them"),
        "dark_gap": (gap_score(gap), hours_conf,
                     f"longest stretch with nothing open: {gap:,.0f} m"),
        "lighting": (lighting, lighting_conf,
                     f"street-light tags for {lit_known:.0%} of the route, "
                     f"satellite night-lights for {viirs_share:.0%}"),
        "surveillance": (density_score(len(cameras), length_m, SURVEILLANCE_TARGET_PER_KM,
                                       floor=0.5),
                         SURVEILLANCE_CONFIDENCE, f"{len(cameras)} mapped CCTV cameras"),
        "essentials": (essentials, essentials_conf, essentials_detail),
        "transit": (density_score(len(transit), length_m, TRANSIT_TARGET_PER_KM),
                    TRANSIT_CONFIDENCE, f"{len(transit)} transit stops in service"),
    }

    weights = {k: w for k, w in profile.weights.items() if k in raw and w > 0}
    weight_sum = sum(weights.values())
    if weight_sum == 0:
        raise ValueError("ScoringProfile needs at least one positive weight")

    scores = {k: raw[k][0] for k in weights}
    confidences = {k: raw[k][1] for k in weights}

    factors = [
        Factor(name=k, score=scores[k], weight=weights[k] / weight_sum,
               contribution=scores[k] * weights[k] / weight_sum * 100,
               confidence=confidences[k], detail=raw[k][2])
        for k in weights
    ]
    factors.sort(key=lambda f: f.contribution, reverse=True)

    stats = {
        "length_m": round(length_m),
        "open_places": len(active),
        "closed_places": sum(1 for p in pois if not p.is_open),
        "longest_gap_m": round(gap),
        "cameras": len(cameras),
        "transit_stops": len(transit),
        "main_road_share": round(route.main_road_share, 3),
        "lit_known_share": round(lit_known, 3),
        "viirs_share": round(viirs_share, 3),
    }
    return RouteScore(
        total=round(weighted_total(scores, weights), 1),
        confidence=round(weighted_total(confidences, weights), 1),
        factors=factors,
        stats=stats,
    )
