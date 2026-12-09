"""Phase 4.3: tests for the scoring formulas (TODO(Ritvik) functions in app/scoring.py).
Pure maths - no database needed. Make them pass one function at a time."""
from datetime import datetime

import pytest

from app.routing import Route
from app.sampling import sample_route
from app.scoring import (coverage_score, density_score, gap_score, lighting_score,
                         longest_gap_m, score_route, weighted_total)
from app.spatial import NearbyPOI, RoadInfo


# ---------------------------------------------------------------- coverage_score
def test_coverage_full_when_every_window_has_a_place():
    spread = [100 + 200 * i for i in range(10)]       # one place in each 200 m window of 2 km
    assert coverage_score(spread, 2000) == pytest.approx(1.0)


def test_coverage_low_when_places_are_clustered():
    clustered = [i * 10 for i in range(20)]           # 20 places, all in the first 200 m
    assert coverage_score(clustered, 2000) == pytest.approx(0.1)


def test_coverage_place_at_the_very_end_is_in_last_window():
    assert coverage_score([2000], 2000) == pytest.approx(0.1)


def test_coverage_counts_each_window_once():
    assert coverage_score([10, 20, 30, 1990], 2000) == pytest.approx(0.2)


def test_coverage_empty_cases():
    assert coverage_score([], 2000) == 0.0
    assert coverage_score([], 0) == 0.0


# ---------------------------------------------------------------- longest_gap_m
def test_longest_gap_includes_start_and_end_stretches():
    assert longest_gap_m([500, 1500], 2000) == pytest.approx(1000)
    assert longest_gap_m([1900], 2000) == pytest.approx(1900)


def test_longest_gap_handles_unsorted_input():
    assert longest_gap_m([1500, 500], 2000) == pytest.approx(1000)


def test_longest_gap_without_places_is_whole_route():
    assert longest_gap_m([], 2000) == pytest.approx(2000)


# ---------------------------------------------------------------- gap_score
@pytest.mark.parametrize("gap, expected", [(0, 1.0), (500, 0.5), (1000, 0.0), (5000, 0.0)])
def test_gap_score_falls_linearly_to_cap(gap, expected):
    assert gap_score(gap, cap_m=1000) == pytest.approx(expected)


# ---------------------------------------------------------------- lighting_score
def test_lighting_known_tags():
    score, known = lighting_score([("yes", 0.3), ("no", 0.3)])
    assert score == pytest.approx(0.5)
    assert known == pytest.approx(1.0)


def test_lighting_unknown_uses_road_prior():
    score, known = lighting_score([("yes", 0.2), (None, 0.2)])
    assert score == pytest.approx(0.6)
    assert known == pytest.approx(0.5)


def test_lighting_special_tags():
    assert lighting_score([("limited", 0.0)])[0] == pytest.approx(0.5)
    assert lighting_score([("disused", 0.9)])[0] == pytest.approx(0.0)
    assert lighting_score([("24/7", 0.0)])[0] == pytest.approx(1.0)


def test_lighting_empty_is_neutral_and_unknown():
    assert lighting_score([]) == (0.5, 0.0)


# ---------------------------------------------------------------- density_score
def test_density_saturates_at_target():
    assert density_score(10, 2000, target_per_km=5) == pytest.approx(1.0)
    assert density_score(50, 2000, target_per_km=5) == pytest.approx(1.0)


def test_density_partial():
    assert density_score(2, 2000, target_per_km=4) == pytest.approx(0.25)


def test_density_floor_makes_absence_neutral():
    assert density_score(0, 2000, target_per_km=5, floor=0.5) == pytest.approx(0.5)
    assert density_score(5, 2000, target_per_km=5, floor=0.5) == pytest.approx(0.75)
    assert density_score(0, 0, target_per_km=5, floor=0.5) == pytest.approx(0.5)


# ---------------------------------------------------------------- weighted_total
def test_weighted_total_is_0_to_100():
    assert weighted_total({"a": 1.0, "b": 0.5}, {"a": 1, "b": 1}) == pytest.approx(75)


def test_weighted_total_normalizes_weights():
    assert weighted_total({"a": 1.0, "b": 0.0}, {"a": 3, "b": 1}) == pytest.approx(75)


def test_weighted_total_ignores_missing_and_zero_weights():
    assert weighted_total({"a": 0.8}, {"a": 2, "b": 5, "c": 0}) == pytest.approx(80)


def test_weighted_total_without_weights_is_zero():
    assert weighted_total({"a": 1.0}, {"a": 0}) == 0.0


# ---------------------------------------------------------------- whole engine
NIGHT = datetime(2026, 12, 9, 23, 0)
TWO_KM_NORTH = [(77.6, 12.9), (77.6, 12.9 + 2000 / 111_194.93)]


def _poi(i: int, along_m: float, category: str = "food") -> NearbyPOI:
    return NearbyPOI(osm_id=i, category=category, subtype=None, name=None, lon=77.6,
                     lat=12.9, sample_idx=0, along_m=along_m, dist_m=10.0,
                     is_open=True, hours_source="osm")


def _score(pois: list[NearbyPOI]):
    route = Route(distance_m=2000, duration_s=240, coordinates=TWO_KM_NORTH,
                  road_class_spans=[(0, 1, "primary")])
    samples = sample_route(route.coordinates, route.duration_s, NIGHT)
    roads = [RoadInfo("primary", None)] * len(samples)
    return score_route(route, samples, pois, roads)


def test_spread_places_beat_clustered_places():
    """The rule from the original RouteWise spec."""
    clustered = [_poi(i, i * 10) for i in range(20)]
    spread = [_poi(i, 100 + 200 * i) for i in range(10)]
    assert _score(spread).total > _score(clustered).total


def test_breakdown_adds_up_to_total():
    result = _score([_poi(i, 100 + 200 * i) for i in range(10)])
    assert sum(f.contribution for f in result.factors) == pytest.approx(result.total, abs=0.2)
    assert 0 <= result.total <= 100
    assert 0 <= result.confidence <= 100
