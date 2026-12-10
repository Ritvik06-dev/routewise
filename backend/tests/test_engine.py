"""Phase 5.3: choose_routes() (TODO(Ritvik) in app/engine.py). No database needed."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.engine import choose_routes

T0 = datetime(2026, 12, 10, 22, 0)


def fake(minutes: float, score: float):
    """Just enough of a ScoredRoute for choose_routes()."""
    return SimpleNamespace(score=SimpleNamespace(total=score),
                           samples=[SimpleNamespace(eta=T0),
                                    SimpleNamespace(eta=T0 + timedelta(minutes=minutes))])


def test_fastest_and_safest_can_differ():
    a, b, c = fake(20, 50), fake(23, 70), fake(25, 60)
    assert choose_routes([a, b, c]) == (a, b)


def test_safest_must_be_within_detour_limit():
    quick, slow_but_safe = fake(20, 40), fake(30, 90)      # 30 > 20 * 1.3 = 26
    assert choose_routes([quick, slow_but_safe]) == (quick, quick)


def test_detour_limit_is_configurable():
    quick, slow_but_safe = fake(20, 40), fake(30, 90)
    assert choose_routes([quick, slow_but_safe], max_detour_ratio=1.6) == (quick, slow_but_safe)


def test_score_tie_goes_to_quicker_route():
    a, b = fake(22, 70), fake(20, 70)
    fastest, safest = choose_routes([a, b])
    assert fastest is b and safest is b


def test_single_route_is_both():
    only = fake(15, 55)
    assert choose_routes([only]) == (only, only)


def test_no_routes_raises():
    with pytest.raises(ValueError):
        choose_routes([])
