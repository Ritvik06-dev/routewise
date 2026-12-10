"""Phase 5.2: grade the intent parser against hand-labelled test sentences.

Each case in backend/eval/intent_cases.json lists what a correct answer looks like.
Lists mean "any of these is acceptable"; null means "don't grade this field".

Functions marked TODO(Ritvik) are yours - tests in tests/test_evaluation.py.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from app.intent import ParsedIntent

CASES_PATH = Path(__file__).resolve().parents[1] / "eval" / "intent_cases.json"


# ===========================================================================
# TODO(Ritvik): the metric
# ===========================================================================

def set_f1(expected: set[str], got: set[str]) -> float:
    """F1 score between two sets - the standard way to grade "did it pick the right items?"

        true_pos  = number of items in BOTH sets
        precision = true_pos / len(got)        (of what it picked, how much was right?)
        recall    = true_pos / len(expected)   (of what it should pick, how much did it find?)
        f1        = 2 * precision * recall / (precision + recall)

    Edge cases:
      - both sets empty                 -> 1.0  (correctly picked nothing)
      - exactly one of them empty       -> 0.0
      - precision + recall == 0         -> 0.0  (no overlap at all)

    e.g. expected {fuel, repair}, got {fuel, atm} -> P = 0.5, R = 0.5, F1 = 0.5
    """
    if not expected and not got:          # correctly picked nothing
        return 1.0
    if not expected or not got:           # picked something when it shouldn't, or nothing when it should
        return 0.0

    true_pos = len(expected & got)
    precision = true_pos / len(got)
    recall = true_pos / len(expected)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


# ===========================================================================
# Plumbing: load cases, grade one answer
# ===========================================================================

@dataclass
class Case:
    id: int
    text: str
    persona: list[str]
    travel_mode: list[str] | None
    time_of_day: list[str] | None
    essentials: list[str]
    essentials_allowed: list[str]
    high: list[str]            # factors that must be rated 2 or more


def load_cases(path: Path = CASES_PATH) -> list[Case]:
    return [Case(**c) for c in json.loads(path.read_text(encoding="utf-8"))]


def grade_case(case: Case, intent: ParsedIntent) -> dict:
    """Score one parsed answer. Every check is 0-1; None = not graded for this case."""
    got_essentials = set(intent.essentials) - set(case.essentials_allowed)
    levels = intent.importance.model_dump()
    high_ok = ([levels[f] >= 2 for f in case.high])

    grades = {
        "persona": float(intent.persona in case.persona),
        "mode": None if case.travel_mode is None else float(intent.travel_mode in case.travel_mode),
        "time": None if case.time_of_day is None else float(intent.time_of_day in case.time_of_day),
        "essentials_f1": set_f1(set(case.essentials), got_essentials),
        "high_factors": None if not high_ok else sum(high_ok) / len(high_ok),
    }
    graded = [v for v in grades.values() if v is not None]
    grades["overall"] = sum(graded) / len(graded)
    return grades
