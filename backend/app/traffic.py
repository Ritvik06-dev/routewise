"""Phase 6.8: realistic travel times from TomTom's traffic data, for OUR route.

GraphHopper knows the roads but not the traffic, so its times are far too optimistic for
Bangalore (13 min where Google says 36). TomTom's Routing API can "reconstruct" a route we
send it (our exact line as supportingPoints) and time it with live + typical traffic for
the departure time. We only use that time; the route itself stays ours.

    slowdown = TomTom seconds / GraphHopper seconds   (per route)

which sample_route() already accepts, so every ETA downstream (stop arrival times,
"open when you pass") gets the traffic too.

Free tier: 2,500 requests/day, one request per route. No key or any failure -> None, and
the caller falls back to the hour-of-day slowdown in sampling.py.
Docs: https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route
"""
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

log = logging.getLogger("routewise.traffic")

TOMTOM_URL = "https://api.tomtom.com/routing/1/calculateRoute"
TIMEOUT_S = 8.0
MAX_SUPPORTING_POINTS = 1000      # plenty to pin the route; keeps the request small
MAX_LENGTH_MISMATCH = 0.15        # TomTom's rebuilt route must be within 15% of ours
MIN_SLOWDOWN, MAX_SLOWDOWN = 0.8, 5.0   # outside this, something went wrong: don't trust it


@dataclass(frozen=True)
class TrafficTime:
    seconds: float                # TomTom's best estimate, with traffic
    no_traffic_seconds: float | None
    delay_seconds: float          # how much of that is traffic
    length_m: float


def api_key() -> str | None:
    return os.getenv("TOMTOM_API_KEY") or None


def thin(coords: list[tuple[float, float]], max_points: int = MAX_SUPPORTING_POINTS):
    """Every k-th point (always keeping the last) so long routes stay under max_points."""
    if len(coords) <= max_points:
        return list(coords)
    step = -(-len(coords) // (max_points - 1))   # ceil division
    out = list(coords[::step])
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out


def build_request(coords: list[tuple[float, float]], departure: datetime | None,
                  key: str, reconstruct: bool = True) -> tuple[str, dict, dict | None]:
    """URL, query params and JSON body. coords are (lon, lat) like the rest of our code.

    reconstruct=False: no body, TomTom plans its OWN route from the first to the last point
    (the fallback below)."""
    (lon0, lat0), (lon1, lat1) = coords[0], coords[-1]
    url = f"{TOMTOM_URL}/{lat0:.6f},{lon0:.6f}:{lat1:.6f},{lon1:.6f}/json"
    params = {
        "key": key,
        "traffic": "true",
        "travelMode": "car",          # two-wheelers use the car network, like GraphHopper
        "computeTravelTimeFor": "all",
        "routeRepresentation": "summaryOnly",
    }
    # Only future departures are sent; "now" (the default) covers everything else.
    # No UTC offset = the origin's local time (Bangalore), which is what we store.
    if departure is not None and departure > datetime.now() + timedelta(minutes=1):
        params["departAt"] = departure.replace(microsecond=0).isoformat()
    if not reconstruct:
        return url, params, None
    body = {"supportingPoints": [{"latitude": round(lat, 6), "longitude": round(lon, 6)}
                                 for lon, lat in thin(coords)]}
    return url, params, body


def parse_summary(data: dict) -> TrafficTime:
    summary = data["routes"][0]["summary"]
    return TrafficTime(
        seconds=float(summary["travelTimeInSeconds"]),
        no_traffic_seconds=(float(summary["noTrafficTravelTimeInSeconds"])
                            if "noTrafficTravelTimeInSeconds" in summary else None),
        delay_seconds=float(summary.get("trafficDelayInSeconds", 0)),
        length_m=float(summary["lengthInMeters"]),
    )


def traffic_time(coords: list[tuple[float, float]], departure: datetime | None,
                 our_length_m: float, client: httpx.Client | None = None,
                 key: str | None = None, reconstruct: bool = True) -> TrafficTime | None:
    """TomTom's traffic time for our route (reconstruct=True), or for TomTom's own route
    between the same two points (reconstruct=False). None on no key / error / bad rebuild."""
    if key is None:            # "" means "explicitly no key" (tests); None = read .env
        key = api_key()
    if not key or len(coords) < 2:
        return None
    url, params, body = build_request(coords, departure, key, reconstruct)

    def send(c: httpx.Client) -> httpx.Response:
        return c.post(url, params=params, json=body) if body else c.get(url, params=params)

    try:
        if client is None:
            with httpx.Client(timeout=TIMEOUT_S) as c:
                resp = send(c)
        else:
            resp = send(client)
        if resp.is_error:
            # TomTom explains what's wrong in the body (never contains our key)
            try:
                reason = resp.json().get("detailedError", {}).get("message") or resp.text[:200]
            except ValueError:
                reason = resp.text[:200]
            log.warning("TomTom traffic time failed: HTTP %s - %s", resp.status_code, reason)
            return None
        result = parse_summary(resp.json())
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        # never log the URL or exception text: the URL contains the API key
        log.warning("TomTom traffic time failed: %s", type(exc).__name__)
        return None
    if (reconstruct and our_length_m > 0
            and abs(result.length_m - our_length_m) / our_length_m > MAX_LENGTH_MISMATCH):
        log.warning("TomTom rebuilt a different route (%.0f m vs our %.0f m); ignoring",
                    result.length_m, our_length_m)
        return None
    log.info("TomTom: %.1f min with traffic (%.1f min delay), %.1f km",
             result.seconds / 60, result.delay_seconds / 60, result.length_m / 1000)
    return result


def _sane(ratio: float) -> float | None:
    return ratio if MIN_SLOWDOWN <= ratio <= MAX_SLOWDOWN else None


def traffic_slowdown(result: TrafficTime | None, graphhopper_seconds: float) -> float | None:
    """TomTom time / GraphHopper time for the SAME route, or None if we shouldn't trust it."""
    if result is None or graphhopper_seconds <= 0:
        return None
    return _sane(result.seconds / graphhopper_seconds)


def pace_slowdown(result: TrafficTime | None, graphhopper_seconds: float,
                  graphhopper_length_m: float) -> float | None:
    """Fallback when TomTom can't rebuild our exact route (e.g. it says a lane we use is
    one-way or restricted: CANNOT_RESTORE_BASEROUTE). Compare PACE instead of time:

        slowdown = (TomTom seconds per metre on its own A->B route)
                   / (GraphHopper seconds per metre on our route)

    Same area, same departure time, so the traffic is roughly the same."""
    if (result is None or result.length_m <= 0
            or graphhopper_seconds <= 0 or graphhopper_length_m <= 0):
        return None
    return _sane((result.seconds / result.length_m) / (graphhopper_seconds / graphhopper_length_m))


@lru_cache(maxsize=256)
def cached_traffic_time(coords: tuple[tuple[float, float], ...], departure_bucket: datetime,
                        our_length_m: float, reconstruct: bool = True) -> TrafficTime | None:
    """Same route + same 10-minute departure window -> reuse the answer (saves free quota).
    For reconstruct=False pass just (start, end) as coords."""
    return traffic_time(list(coords), departure_bucket, our_length_m, reconstruct=reconstruct)


def departure_bucket(departure: datetime) -> datetime:
    return departure.replace(minute=departure.minute - departure.minute % 10,
                             second=0, microsecond=0)
