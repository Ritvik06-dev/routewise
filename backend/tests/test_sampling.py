from datetime import datetime, timedelta

from app.sampling import sample_route, slowdown_factor

# A straight 1 km line going north (1 degree of latitude ~ 111,195 m)
ONE_KM_NORTH = [(77.6, 12.9), (77.6, 12.9 + 1000 / 111_194.93)]
NIGHT = datetime(2026, 12, 9, 23, 0)


def test_samples_every_50m_including_both_ends():
    samples = sample_route(ONE_KM_NORTH, duration_s=120, departure=NIGHT)
    assert len(samples) == 21                 # 0, 50, 100, ... 1000
    assert samples[0].dist_m == 0
    assert abs(samples[-1].dist_m - 1000) < 1


def test_eta_increases_and_uses_slowdown():
    samples = sample_route(ONE_KM_NORTH, duration_s=600, departure=NIGHT)
    etas = [s.eta for s in samples]
    assert etas == sorted(etas)
    expected_end = NIGHT + timedelta(seconds=600 * slowdown_factor(NIGHT))
    assert abs((samples[-1].eta - expected_end).total_seconds()) < 1


def test_peak_hour_is_slower_than_night():
    assert slowdown_factor(datetime(2026, 12, 9, 18, 0)) > slowdown_factor(NIGHT)