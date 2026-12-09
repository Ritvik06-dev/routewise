from datetime import datetime

from app.hours import is_open

WED_10AM = datetime(2026, 12, 9, 10, 0)
WED_3AM = datetime(2026, 12, 9, 3, 0)
SAT_10AM = datetime(2026, 12, 12, 10, 0)


def test_real_osm_hours_are_used():
    assert is_open("food", "cafe", "Mo-Fr 09:00-17:00", WED_10AM) == (True, "osm")
    assert is_open("food", "cafe", "Mo-Fr 09:00-17:00", SAT_10AM) == (False, "osm")


def test_missing_hours_fall_back_to_assumed():
    assert is_open("food", "cafe", None, WED_3AM) == (False, "assumed")
    assert is_open("police", "police", None, WED_3AM) == (True, "assumed")


def test_invalid_osm_hours_fall_back_to_assumed():
    assert is_open("food", "cafe", "open when owner feels like it", WED_10AM) == (True, "assumed")


def test_subtype_overrides_category():
    assert is_open("medical", "clinic", None, WED_3AM) == (False, "assumed")
    assert is_open("medical", "hospital", None, WED_3AM) == (True, "assumed")


def test_lamps_and_cameras_are_always_present():
    assert is_open("lighting", "street_lamp", None, WED_3AM) == (True, "always")