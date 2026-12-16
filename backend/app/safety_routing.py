"""Phase 7.2: ask GraphHopper to SEARCH for a safer route, not just rank its alternatives.

GraphHopper "custom models" let us change how attractive each road is, per request.
We discourage minor lanes (residential, service, unnamed roads) in proportion to how much
this user cares about the factors those lanes hurt: main roads, lighting, empty stretches
and open places. The route GraphHopper finds is then scored like any other.

The two formulas are Ritvik's - tests in tests/test_safety_routing.py.
"""

from app.scoring import ScoringProfile

# Factors that minor lanes make worse (residential lanes are darker and emptier at night)
ROAD_SENSITIVE_FACTORS = ("main_road", "lighting", "dark_gap", "open_places")

# GraphHopper custom-model conditions (road_class values are UPPERCASE enums)
MINOR_ROADS = (
    "road_class == RESIDENTIAL || road_class == SERVICE || "
    "road_class == UNCLASSIFIED || road_class == LIVING_STREET || "
    "road_class == TRACK"
)
MEDIUM_ROADS = "road_class == TERTIARY"

MAX_MINOR_PENALTY = 0.7    # at full strength minor lanes become 0.3x as attractive
MAX_MEDIUM_PENALTY = 0.35  # and tertiary roads 0.65x
MIN_STRENGTH = 0.2         # below this, a safety search isn't worth the extra request


# ===========================================================================
# The two formulas
# ===========================================================================
def safety_strength(profile: ScoringProfile) -> float:
    """0-1: how much of this user's scoring weight sits on road-sensitive factors.

        strength = (sum of weights for the names in ROAD_SENSITIVE_FACTORS)
                   / (sum of ALL weights in profile.weights)

    A name missing from profile.weights counts as 0. Total weight 0 -> return 0.0.

    e.g. weights {main_road 4, lighting 4, dark_gap 2, open_places 2, surveillance 1,
                  essentials 4, transit 0}  ->  (4+4+2+2) / 17 = 0.706
    """
    road_weight = sum(profile.weights.get(name, 0) for name in ROAD_SENSITIVE_FACTORS)
    total_weight = sum(profile.weights.values())
    if total_weight == 0:
        return 0.0
    return road_weight / total_weight


def safety_custom_model(strength: float) -> dict:
    """GraphHopper custom model that discourages minor roads, scaled by strength (0-1).

        minor  = 1 - MAX_MINOR_PENALTY  * strength     (round to 2 decimals)
        medium = 1 - MAX_MEDIUM_PENALTY * strength     (round to 2 decimals)

    Return exactly this shape (GraphHopper's JSON format):

        {"priority": [
            {"if": MINOR_ROADS,       "multiply_by": minor},
            {"else_if": MEDIUM_ROADS, "multiply_by": medium},
        ]}

    e.g. strength 1.0 -> minor 0.3, medium 0.65;  strength 0 -> both 1.0 (no change)
    """
    minor = round(1 - MAX_MINOR_PENALTY * strength, 2)
    medium = round(1 - MAX_MEDIUM_PENALTY * strength, 2)
    return {
        "priority": [
            {"if": MINOR_ROADS, "multiply_by": minor},
            {"else_if": MEDIUM_ROADS, "multiply_by": medium},
        ]
    }
