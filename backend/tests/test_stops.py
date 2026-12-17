"""Phase 6.7 tests: picking actual places to stop at. No database needed."""
from datetime import datetime, timedelta

import pytest

from app.hours import open_until
from app.sampling import SamplePoint
from app.spatial import NearbyPOI
from app.stops import STOP_CATEGORIES, plan_stops, stop_cost, window_penalty

NIGHT = datetime(2026, 12, 17, 22, 0)
ROUTE_M = 10_000


def _samples(n: int = 201) -> list[SamplePoint]:
    """A sample every 50 m over 10 km, one minute apart."""
    return [SamplePoint(77.6, 12.9, i * 50.0, NIGHT + timedelta(minutes=i)) for i in range(n)]


def _poi(osm_id, category, along_m, dist_m=10.0, name="Somewhere", is_open=True,
         source="osm", hours="24/7"):
    return NearbyPOI(osm_id, category, None, name, 77.6, 12.9, int(along_m // 50), along_m,
                     dist_m, is_open, source, hours)


@pytest.mark.parametrize("fraction, expected", [(0.3, 0.0), (0.8, 0.3), (0.0, 0.05), (0.5, 0.0)])
def test_window_penalty(fraction, expected):
    assert window_penalty(fraction, (0.05, 0.5)) == pytest.approx(expected)


def test_cost_prefers_on_route_named_real_hours_in_window():
    best = _poi(1, "fuel", 3_000, dist_m=0)
    assert stop_cost(best, ROUTE_M, (0.05, 0.5)) == pytest.approx(0.0)
    assert stop_cost(_poi(2, "fuel", 3_000, dist_m=75), ROUTE_M, (0.05, 0.5)) == pytest.approx(1.0)
    assert stop_cost(_poi(3, "fuel", 9_000, dist_m=0), ROUTE_M, (0.05, 0.5)) == pytest.approx(0.8)
    assert stop_cost(_poi(4, "fuel", 3_000, dist_m=0, name=None), ROUTE_M, (0.05, 0.5)) == pytest.approx(0.3)
    assert stop_cost(_poi(5, "fuel", 3_000, dist_m=0, source="assumed"), ROUTE_M, (0.05, 0.5)) == pytest.approx(0.2)


def test_cost_survives_zero_length_route():
    assert stop_cost(_poi(1, "fuel", 0, dist_m=0), 0, (0.05, 0.5)) == pytest.approx(0.1)


def test_plan_picks_early_fuel_and_skips_closed_places():
    pois = [
        _poi(1, "fuel", 9_500),                  # right at the end: poor fit for fuel
        _poi(2, "fuel", 2_500),                  # early: the one we want
        _poi(3, "fuel", 1_000, is_open=False),   # closed when we pass: never offered
        _poi(4, "food", 6_000),
    ]
    plans = plan_stops(pois, _samples(), ["fuel", "food"], ROUTE_M)
    assert [p.category for p in plans] == ["fuel", "food"]           # order the user asked
    assert [o.poi.osm_id for o in plans[0].options] == [2, 1]
    assert plans[0].options[0].eta == NIGHT + timedelta(minutes=50)  # sample 50 = 2.5 km
    assert plans[1].options[0].poi.osm_id == 4


def test_plan_only_for_stop_worthy_categories_and_caps_options():
    pois = [_poi(i, "food", 1_000 * i) for i in range(1, 7)] + [_poi(99, "police", 5_000)]
    plans = plan_stops(pois, _samples(), ["police", "transit", "food"], ROUTE_M)
    assert [p.category for p in plans] == ["food"]     # nobody "stops at" police or a bus stop
    assert len(plans[0].options) == 3
    assert "police" not in STOP_CATEGORIES


def test_plan_reports_nothing_open():
    plans = plan_stops([_poi(1, "atm", 2_000, is_open=False)], _samples(), ["atm"], ROUTE_M)
    assert plans[0].options == []


def test_open_until_uses_real_then_assumed_hours():
    assert open_until("food", None, "10:00-22:30", datetime(2026, 12, 17, 21, 0)) == \
        datetime(2026, 12, 17, 22, 30)
    # no OSM hours: fuel is assumed 06:00-23:00
    assert open_until("fuel", None, None, datetime(2026, 12, 17, 21, 0)) == \
        datetime(2026, 12, 17, 23, 0)
    assert open_until("atm", None, None, NIGHT) is None          # assumed 24/7
    assert open_until("lighting", None, None, NIGHT) is None


def test_plan_skips_places_about_to_close():
    # passes at 22:00 + 10 min; the first closes at 22:15 (too soon), the second at 23:00
    pois = [_poi(1, "food", 500, hours="10:00-22:15"), _poi(2, "food", 600, hours="10:00-23:00")]
    plans = plan_stops(pois, _samples(), ["food"], ROUTE_M)
    assert [o.poi.osm_id for o in plans[0].options] == [2]
