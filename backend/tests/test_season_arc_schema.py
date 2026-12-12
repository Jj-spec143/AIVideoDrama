"""Validation tests for complete season arc plans."""

import pytest
from pydantic import ValidationError

from app.schemas.generation import SeasonArcPlan


def valid_plan() -> dict[str, object]:
    return {
        "season_number": 1,
        "season_premise": "A family uncovers a buried secret.",
        "beginning": "The mystery begins.",
        "middle": "The stakes escalate.",
        "finale": "The truth comes to light.",
        "arcs": [
            {
                "arc_number": index + 1,
                "episode_start": index * 10 + 1,
                "episode_end": (index + 1) * 10,
                "narrative_function": f"Arc {index + 1} develops the mystery.",
                "major_turning_point": f"Arc {index + 1} changes the stakes.",
                "continuity_constraints": [],
            }
            for index in range(12)
        ],
    }


def test_season_arc_plan_covers_all_120_episodes() -> None:
    plan = SeasonArcPlan.model_validate(valid_plan())
    assert len(plan.arcs) == 12
    assert plan.arcs[0].episode_start == 1
    assert plan.arcs[-1].episode_end == 120


@pytest.mark.parametrize(
    ("start", "end"),
    [(2, 10), (1, 9), (1, 11)],
)
def test_season_arc_plan_rejects_gaps_and_overlaps(start: int, end: int) -> None:
    payload = valid_plan()
    arcs = payload["arcs"]
    arcs[0]["episode_start"] = start
    arcs[0]["episode_end"] = end
    with pytest.raises(ValidationError):
        SeasonArcPlan.model_validate(payload)
