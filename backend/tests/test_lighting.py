"""Phase 4.4: tests for app/lighting.py (TODO(Ritvik) formulas + grid lookup)."""
import math

import pytest

from app.lighting import NightLightGrid, blend_priors, brightness_to_prior


# ---------------------------------------------------------------- brightness_to_prior
def test_brightness_dark_and_bright_ends():
    assert brightness_to_prior(20, dark=20, bright=400) == pytest.approx(0.0)
    assert brightness_to_prior(400, dark=20, bright=400) == pytest.approx(1.0)


def test_brightness_is_clamped():
    assert brightness_to_prior(0, dark=20, bright=400) == pytest.approx(0.0)
    assert brightness_to_prior(1800, dark=20, bright=400) == pytest.approx(1.0)


def test_brightness_uses_log_scale():
    # the log-midpoint of 20 and 400 is ~90.8, not the plain average 210
    log_mid = math.sqrt(21 * 401) - 1
    assert brightness_to_prior(log_mid, dark=20, bright=400) == pytest.approx(0.5)
    assert brightness_to_prior(210, dark=20, bright=400) > 0.7


def test_brightness_increases_with_value():
    values = [brightness_to_prior(v, dark=20, bright=400) for v in (25, 50, 100, 200, 350)]
    assert values == sorted(values)


# ---------------------------------------------------------------- blend_priors
def test_blend_without_satellite_keeps_road_prior():
    assert blend_priors(None, 0.35) == pytest.approx(0.35)


def test_blend_weights_satellite_and_road():
    assert blend_priors(1.0, 0.0, viirs_weight=0.6) == pytest.approx(0.6)
    assert blend_priors(0.5, 0.5, viirs_weight=0.6) == pytest.approx(0.5)


# ---------------------------------------------------------------- grid plumbing
def test_grid_returns_nearest_pixel(tmp_path):
    f = tmp_path / "tiny.xyz"
    f.write_text("77.0 13.0 100\n77.1 13.0 200\n77.0 12.9 300\n77.1 12.9 400\n")
    grid = NightLightGrid(f)
    assert grid.value_at(77.02, 13.01) == 100
    assert grid.value_at(77.09, 12.91) == 400
    assert grid.value_at(80.0, 20.0) is None
