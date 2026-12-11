"""Tests for hierarchical generation, concurrency limits, and runtime estimates."""

import asyncio
from typing import TypeVar

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas.generation import SeasonArc, SeasonArcPlan
from app.schemas.story import (
    DialogueLine,
    EpisodeOutline,
    EpisodeScript,
    ScriptScene,
    SeriesBible,
)
from app.services.mock_text_provider import MockTextGenerationProvider
from app.services.story_generation import (
    StoryGenerationService,
    estimate_script_runtime_seconds,
    runtime_is_within_tolerance,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def bible() -> SeriesBible:
    return SeriesBible(
        title="Glass Harbor",
        logline="A reporter uncovers a coastal conspiracy.",
        premise="A reporter investigates her brother's disappearance.",
        genre="Mystery drama",
        tone="Suspenseful",
        target_audience="Adults",
        characters=[
            {
                "character_id": "mara",
                "name": "Mara",
                "role": "protagonist",
                "biography": "An investigative reporter.",
                "motivation": "Find her missing brother.",
            }
        ],
    )


def arc_plan() -> SeasonArcPlan:
    return SeasonArcPlan(
        season_number=1,
        season_premise="A reporter uncovers a conspiracy.",
        beginning="A disappearance launches the investigation.",
        middle="The investigation reveals a hidden network.",
        finale="The reporter exposes the conspiracy.",
        arcs=[
            SeasonArc(
                arc_number=1,
                episode_start=1,
                episode_end=120,
                narrative_function="Escalating investigation",
                major_turning_point="The reporter discovers the source.",
            )
        ],
    )


def outline(number: int) -> dict[str, object]:
    return {
        "episode_number": number,
        "title": f"Episode {number}",
        "synopsis": "Mara follows a new lead.",
        "central_conflict": "The lead puts her at risk.",
        "hook": "A stranger recognizes her.",
        "cliffhanger": "The stranger reveals a secret.",
        "key_developments": ["Mara finds new evidence."],
    }


class TrackingOutlineProvider:
    def __init__(self) -> None:
        self.active = 0
        self.maximum_active = 0

    async def generate_structured(
        self,
        output_schema: type[SchemaT],
        prompt: str,
        *,
        context: dict[str, object] | None = None,
    ) -> SchemaT:
        self.active += 1
        self.maximum_active = max(self.maximum_active, self.active)
        try:
            await asyncio.sleep(0.01)
            number = int((context or {})["episode_number"])
            return output_schema.model_validate(outline(number))
        finally:
            self.active -= 1


def test_season_arc_plan_requires_complete_episode_coverage() -> None:
    payload = arc_plan().model_dump()
    payload["arcs"][0]["episode_end"] = 119
    with pytest.raises(ValidationError, match="cover all 120"):
        SeasonArcPlan.model_validate(payload)


@pytest.mark.anyio
async def test_season_outlines_are_ordered_and_use_requested_runtime() -> None:
    provider = MockTextGenerationProvider([outline(1), outline(2)])
    service = StoryGenerationService(provider, max_concurrency=2)
    generated = await service.generate_season_outlines(
        bible(),
        arc_plan(),
        episode_numbers=[1, 2],
        target_duration_seconds=150,
    )
    assert [episode.episode_number for episode in generated.episodes] == [1, 2]
    assert all(item.target_duration_seconds == 150 for item in generated.episodes)


@pytest.mark.anyio
async def test_season_generation_respects_bounded_concurrency() -> None:
    provider = TrackingOutlineProvider()
    service = StoryGenerationService(provider, max_concurrency=2)
    await service.generate_season_outlines(
        bible(),
        arc_plan(),
        episode_numbers=[1, 2, 3, 4, 5, 6],
    )
    assert provider.maximum_active == 2


def test_runtime_estimator_uses_dialogue_and_action_when_longer_than_scene_floor() -> None:
    script = EpisodeScript(
        episode_number=1,
        title="The First Clue",
        scenes=[
            ScriptScene(
                scene_number=1,
                heading="INT. NEWSROOM - NIGHT",
                action=" ".join(["Mara"] * 90),
                dialogue=[
                    DialogueLine(
                        speaker_character_id="mara",
                        text=" ".join(["Wait"] * 150),
                    )
                ],
                estimated_duration_seconds=20,
            )
        ],
    )
    assert estimate_script_runtime_seconds(script) == 90
    assert runtime_is_within_tolerance(
        script,
        target_duration_seconds=90,
        tolerance_ratio=0.15,
    )
    assert not runtime_is_within_tolerance(script, target_duration_seconds=180)
