"""Phase 6.7: turn "I need a fuel stop and a cafe" into actual places to stop at.

The essentials factor (scoring.py) already rewards routes that PASS open fuel pumps and
cafes. This module goes one step further: for each essential the user asked for, it picks
the best open place on a route, plus a couple of alternatives the UI can swap to. The
frontend shows them as numbered stops and sends them to Google Maps as waypoints.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.hours import open_until
from app.sampling import SamplePoint
from app.spatial import POI_RADIUS_M, NearbyPOI

# Essentials you actually stop AT. Police stations, hospitals and bus stops are places
# you want to PASS (the essentials factor rewards that); nobody plans a stop at one.
STOP_CATEGORIES = ("fuel", "ev_charging", "food", "atm", "pharmacy", "repair", "shop")

# Where along the trip each kind of stop fits best, as a fraction of the route (0 = start,
# 1 = destination). ASSUMPTIONS - document in the README:
PREFERRED_WINDOW: dict[str, tuple[float, float]] = {
    "fuel": (0.05, 0.5),          # fill up early in the trip, not just before arriving
    "ev_charging": (0.2, 0.7),    # once you've used some charge, but with range to spare
    "food": (0.25, 0.9),          # a break somewhere along the way, not at the doorstep
    "atm": (0.0, 0.6),            # cash early, before you need it
}
DEFAULT_WINDOW = (0.05, 0.95)      # anywhere except right at the start or the end

MAX_OPTIONS = 3                    # best stop + 2 alternatives to swap to
MIN_TIME_BEFORE_CLOSING = timedelta(minutes=20)  # arriving 1 min before it shuts is no stop
UNNAMED_PENALTY = 0.3              # "Unnamed fuel station" is hard to find
ASSUMED_HOURS_PENALTY = 0.2        # we only GUESS it's open (no OSM opening_hours)
POSITION_WEIGHT = 2.0              # being outside the window matters more than 75 m


@dataclass
class StopOption:
    poi: NearbyPOI
    eta: datetime                  # when you reach it
    open_until: datetime | None    # None = 24/7 (or no closing within a day)
    cost: float                    # lower = better


@dataclass
class StopPlan:
    category: str
    options: list[StopOption]      # best first; empty = nothing open on this route


def window_penalty(fraction: float, window: tuple[float, float]) -> float:
    """How far `fraction` (0-1 along the route) is outside `window`. 0 inside it.

    window_penalty(0.3, (0.05, 0.5)) == 0      inside
    window_penalty(0.8, (0.05, 0.5)) == 0.3    0.3 past the end of the window
    window_penalty(0.0, (0.05, 0.5)) == 0.05   just before the start
    """
    lo, hi = window
    if fraction < lo:
        return lo - fraction
    if fraction > hi:
        return fraction - hi
    return 0.0


def stop_cost(poi: NearbyPOI, route_length_m: float, window: tuple[float, float]) -> float:
    """How good a stop this place is. LOWER = BETTER. Sum of four parts:

      closeness = poi.dist_m / POI_RADIUS_M
                  (0 = right on the route ... 1 = at the 75 m edge)
      position  = POSITION_WEIGHT * window_penalty(poi.along_m / route_length_m, window)
                  (0 when it sits in the preferred part of the trip)
      unnamed   = UNNAMED_PENALTY if the place has no name, else 0
      guessed   = ASSUMED_HOURS_PENALTY if poi.hours_source == "assumed", else 0

    Guard route_length_m <= 0 by treating the fraction as 0.
    """
    fraction = poi.along_m / route_length_m if route_length_m > 0 else 0.0
    closeness = poi.dist_m / POI_RADIUS_M
    position = POSITION_WEIGHT * window_penalty(fraction, window)
    unnamed = UNNAMED_PENALTY if not poi.name else 0.0
    guessed = ASSUMED_HOURS_PENALTY if poi.hours_source == "assumed" else 0.0
    return closeness + position + unnamed + guessed


def plan_stops(
    pois: list[NearbyPOI],
    samples: list[SamplePoint],
    essentials: list[str],
    route_length_m: float,
) -> list[StopPlan]:
    """One StopPlan per stop-worthy essential, in the order the user asked for them."""
    plans = []
    for category in essentials:
        if category not in STOP_CATEGORIES:
            continue
        window = PREFERRED_WINDOW.get(category, DEFAULT_WINDOW)
        options, seen = [], set()
        for poi in pois:
            if poi.category != category or not poi.is_open or poi.osm_id in seen:
                continue
            seen.add(poi.osm_id)
            eta = samples[poi.sample_idx].eta
            closes = open_until(poi.category, poi.subtype, poi.opening_hours, eta)
            if closes is not None and closes - eta < MIN_TIME_BEFORE_CLOSING:
                continue
            options.append(
                StopOption(
                    poi=poi,
                    eta=eta,
                    open_until=closes,
                    cost=stop_cost(poi, route_length_m, window),
                )
            )
        options.sort(key=lambda o: o.cost)
        plans.append(StopPlan(category, options[:MAX_OPTIONS]))
    return plans
