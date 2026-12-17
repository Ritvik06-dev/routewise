"""Phase 4.1: is a POI open at a given moment? Real OSM hours first, assumed hours otherwise."""
from datetime import datetime, timedelta
from functools import lru_cache

from opening_hours import OpeningHours

#Physical things that don't "close" - a lamp or a camera is there at 3am too
ALWAYS_PRESENT = {"lighting", "surveillance"}

# ASSUMED hours for when OSM has none (true for ~90% of POIs - see docs/data_audit.md).
# Written in OSM opening_hours syntax so the same parser handles both.
# These are documented assumptions for Bangalore: list them in the README.
DEFAULT_HOURS_BY_SUBTYPE = {
    "hospital": "24/7",
    "clinic": "Mo-Sa 09:00-21:00",
    "doctors": "Mo-Sa 09:00-21:00",
    "metro": "05:00-23:00",
}
DEFAULT_HOURS_BY_CATEGORY = {
    "medical": "24/7",
    "pharmacy": "08:00-23:00",
    "police": "24/7",
    "fuel": "06:00-23:00",
    "ev_charging": "24/7",
    "food": "08:00-23:00",
    "atm": "24/7",
    "repair": "09:00-21:00",
    "shop": "07:00-23:00",
    "transit": "05:00-23:00",
}

@lru_cache(maxsize=4096)
def _parse(expression: str)-> OpeningHours | None:
    """Parse each distinct hours string once and reuse it.
    Returns None for invalid OSM text (volunteers type all sorts of things)."""
    try:
        return OpeningHours(expression)
    except Exception:
        return None

def is_open(category: str, subtype: str | None, osm_hours: str | None,
            at: datetime) -> tuple[bool,str]:
    """Is this POI open at `at` (naive datetime in Bangalore local time)?

    Returns (open?, source) where source is:
      'always'  - lamps/cameras, not time-dependent
      'osm'     - real hours from OpenStreetMap (trust more)
      'assumed' - our category default (trust less)
    """
    if category in ALWAYS_PRESENT:
        return True, "always"

    if osm_hours:
        parsed = _parse(osm_hours.strip())
        if parsed is not None:
            return parsed.is_open(at), "osm"

    default = (DEFAULT_HOURS_BY_SUBTYPE.get(subtype)
               or DEFAULT_HOURS_BY_CATEGORY.get(category, "24/7"))
    return _parse(default).is_open(at), "assumed"


def _hours_for(category: str, subtype: str | None, osm_hours: str | None) -> tuple[OpeningHours, str]:
    """The parsed hours we'd use for this POI, and their source ('osm' | 'assumed')."""
    if osm_hours:
        parsed = _parse(osm_hours.strip())
        if parsed is not None:
            return parsed, "osm"
    default = (DEFAULT_HOURS_BY_SUBTYPE.get(subtype)
               or DEFAULT_HOURS_BY_CATEGORY.get(category, "24/7"))
    return _parse(default), "assumed"


def open_until(category: str, subtype: str | None, osm_hours: str | None,
               at: datetime) -> datetime | None:
    """When a place that is open at `at` closes next. None = doesn't close within a day (24/7).

    Phase 6.7 uses this for "open till 23:00" on planned stops."""
    if category in ALWAYS_PRESENT:
        return None
    hours, _ = _hours_for(category, subtype, osm_hours)
    change = hours.next_change(at)
    if change is None or change - at > timedelta(hours=24):
        return None
    return change
