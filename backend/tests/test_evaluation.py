"""Phase 5.2 tests: the F1 metric (TODO(Ritvik)), grading, and the test-case file itself."""
import pytest

from app.evaluation import grade_case, load_cases, set_f1
from app.intent import PERSONA_PRESETS, FactorImportance, ParsedIntent


# ---------------------------------------------------------------- set_f1
def test_f1_perfect_match():
    assert set_f1({"fuel", "repair"}, {"repair", "fuel"}) == pytest.approx(1.0)


def test_f1_partial_overlap():
    assert set_f1({"fuel", "repair"}, {"fuel", "atm"}) == pytest.approx(0.5)


def test_f1_missed_one_of_two():
    # P = 1/1, R = 1/2 -> F1 = 2/3
    assert set_f1({"fuel", "repair"}, {"fuel"}) == pytest.approx(2 / 3)


def test_f1_no_overlap():
    assert set_f1({"fuel"}, {"atm"}) == 0.0


def test_f1_empty_sets():
    assert set_f1(set(), set()) == 1.0
    assert set_f1({"fuel"}, set()) == 0.0
    assert set_f1(set(), {"fuel"}) == 0.0


# ---------------------------------------------------------------- grading plumbing
def test_grade_perfect_rider_answer():
    case = load_cases()[0]                                    # Swiggy rider at night
    grades = grade_case(case, PERSONA_PRESETS["delivery_rider"])
    assert grades["persona"] == 1.0 and grades["mode"] == 1.0 and grades["time"] == 1.0
    assert grades["essentials_f1"] == 1.0
    assert grades["overall"] == pytest.approx(1.0)


def test_grade_allowed_extras_are_not_punished():
    case = next(c for c in load_cases() if c.id == 5)         # student, "shops open"
    intent = PERSONA_PRESETS["student"].model_copy(update={"essentials": ["shop"]})
    assert grade_case(case, intent)["essentials_f1"] == 1.0


def test_grade_wrong_persona_lowers_overall():
    case = load_cases()[0]
    grades = grade_case(case, PERSONA_PRESETS["tourist"])
    assert grades["persona"] == 0.0 and grades["overall"] < 0.6


# ---------------------------------------------------------------- the case file
def test_case_file_is_valid():
    cases = load_cases()
    assert len(cases) == 25
    assert len({c.id for c in cases}) == 25
    factors = set(FactorImportance.model_fields)
    fields = ParsedIntent.model_fields
    personas = set(fields["persona"].annotation.__args__)
    modes = set(fields["travel_mode"].annotation.__args__)
    times = set(fields["time_of_day"].annotation.__args__)
    for c in cases:
        assert set(c.persona) <= personas, c.id
        assert c.travel_mode is None or set(c.travel_mode) <= modes, c.id
        assert c.time_of_day is None or set(c.time_of_day) <= times, c.id
        assert set(c.high) <= factors, c.id
