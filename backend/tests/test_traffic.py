"""Phase 6.8 tests: TomTom traffic times. No network: httpx.MockTransport fakes TomTom."""
import json
from datetime import datetime, timedelta

import httpx
import pytest

from app.traffic import (build_request, departure_bucket, pace_slowdown, thin,
                         traffic_slowdown, traffic_time, TrafficTime)

COORDS = [(77.60, 12.90), (77.61, 12.91), (77.62, 12.92)]   # (lon, lat)


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _summary(seconds=1800, length=3000, no_traffic=900, delay=900):
    return {"routes": [{"summary": {"travelTimeInSeconds": seconds, "lengthInMeters": length,
                                    "noTrafficTravelTimeInSeconds": no_traffic,
                                    "trafficDelayInSeconds": delay}}]}


def test_request_uses_lat_lon_order_and_our_line_as_supporting_points():
    url, params, body = build_request(COORDS, None, "KEY")
    assert url.endswith("/12.900000,77.600000:12.920000,77.620000/json")   # lat,lon for TomTom
    assert body["supportingPoints"][1] == {"latitude": 12.91, "longitude": 77.61}
    assert params["traffic"] == "true" and "departAt" not in params      # "now" by default


def test_future_departure_is_sent_without_offset():
    later = (datetime.now() + timedelta(hours=3)).replace(microsecond=0)
    _, params, _ = build_request(COORDS, later, "KEY")
    assert params["departAt"] == later.isoformat()


def test_thin_keeps_ends_and_caps_size():
    coords = [(float(i), 0.0) for i in range(5000)]
    out = thin(coords, max_points=1000)
    assert len(out) <= 1000 and out[0] == coords[0] and out[-1] == coords[-1]


def test_traffic_time_parses_summary():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert len(json.loads(request.content)["supportingPoints"]) == 3
        return httpx.Response(200, json=_summary())
    result = traffic_time(COORDS, None, 3000, client=_client(handler), key="KEY")
    assert result == TrafficTime(1800.0, 900.0, 900.0, 3000.0)


@pytest.mark.parametrize("response", [
    httpx.Response(403, json={"error": "bad key"}),
    httpx.Response(200, json={"routes": []}),
    httpx.Response(200, json=_summary(length=6000)),     # rebuilt a different route
])
def test_traffic_time_returns_none_when_untrustworthy(response):
    result = traffic_time(COORDS, None, 3000, client=_client(lambda r: response), key="KEY")
    assert result is None


def test_no_key_means_no_request():
    def handler(request):
        raise AssertionError("should not call TomTom without a key")
    assert traffic_time(COORDS, None, 3000, client=_client(handler), key="") is None


def test_slowdown_is_ratio_within_sane_bounds():
    tt = TrafficTime(1800.0, 900.0, 900.0, 3000.0)
    assert traffic_slowdown(tt, 600) == pytest.approx(3.0)       # 30 min vs GraphHopper's 10
    assert traffic_slowdown(tt, 60) is None                      # 30x: something's wrong
    assert traffic_slowdown(None, 600) is None


def test_departure_bucket_rounds_down_to_10_minutes():
    assert departure_bucket(datetime(2026, 12, 17, 23, 17, 42)) == datetime(2026, 12, 17, 23, 10)


def test_fallback_asks_for_tomtoms_own_route_with_get():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET" and not request.content     # no supporting points
        return httpx.Response(200, json=_summary(seconds=1500, length=10_000))
    result = traffic_time(COORDS, None, 0.0, client=_client(handler), key="KEY", reconstruct=False)
    assert result is not None and result.length_m == 10_000        # no length check here


def test_pace_slowdown_compares_seconds_per_metre():
    # TomTom: 1500 s for 10 km = 0.15 s/m; GraphHopper: 600 s for 8 km = 0.075 s/m -> x2
    tt = TrafficTime(1500.0, None, 0.0, 10_000.0)
    assert pace_slowdown(tt, 600, 8_000) == pytest.approx(2.0)
    assert pace_slowdown(None, 600, 8_000) is None
    assert pace_slowdown(tt, 600, 0) is None


def test_engine_falls_back_to_area_pace_when_rebuild_fails(monkeypatch):
    from app import engine
    from app.routing import Route

    route = Route(distance_m=8_000, duration_s=600, coordinates=COORDS,
                  road_class_spans=[(0, 2, "primary")])

    def fake(coords, bucket, length, reconstruct=True):
        # exact rebuild fails (CANNOT_RESTORE_BASEROUTE), TomTom's own route works
        return None if reconstruct else TrafficTime(1500.0, None, 0.0, 10_000.0)

    calls = []

    def counting(*args, **kwargs):
        calls.append(kwargs.get("reconstruct", True))
        return fake(*args, **kwargs)

    monkeypatch.setattr(engine, "cached_traffic_time", counting)
    results = engine._traffic_slowdowns([route, route], datetime(2026, 12, 17, 23, 0))
    assert results == [(pytest.approx(2.0), "traffic_area")] * 2
    assert calls.count(False) == 1          # the fallback is asked once per trip, not per route
