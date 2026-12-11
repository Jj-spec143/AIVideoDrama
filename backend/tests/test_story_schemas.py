"""Validation tests for structured story-generation contracts."""

import pytest
from pydantic import ValidationError

from app.schemas.story import (
    CharacterProfile,
    CharacterRelationship,
    EpisodeOutline,
    EpisodeScript,
    ScriptScene,
    SeasonOutlineBatch,
    SeriesBible,
)
from app.services.mock_text_provider import MockTextGenerationProvider


def character() -> CharacterProfile:
    return CharacterProfile(
        character_id="maya",
        name="Maya Santos",
        role="protagonist",
        biography="A determined investigative journalist.",
        motivation="Find the truth about her brother.",
    )


def test_series_bible_validates_relationship_references() -> None:
    bible = SeriesBible(
        title="The Last Signal",
        logline="A journalist uncovers a hidden conspiracy.",
        premise="A missing-person investigation reveals a larger secret.",
        genre="Mystery drama",
        tone="Suspenseful and emotional",
        target_audience="Young adults",
        characters=[character()],
    )
    assert bible.schema_version == 1
    assert bible.characters[0].character_id == "maya"

    with pytest.raises(ValidationError):
        SeriesBible(
            title="Broken Story",
            logline="A story",
            premise="A premise",
            genre="Drama",
            tone="Serious",
            target_audience="Adults",
            characters=[character()],
            relationships=[
                CharacterRelationship(
                    character_a_id="maya",
                    character_b_id="unknown",
                    relationship="rivalry",
                    description="They compete.",
                )
            ],
        )


def test_season_outline_rejects_duplicate_episode_numbers() -> None:
    episode = EpisodeOutline(
        episode_number=1,
        title="The First Clue",
        synopsis="Maya finds a cryptic recording.",
        central_conflict="The recording puts her at risk.",
        hook="Someone knows she has it.",
        cliffhanger="A familiar voice calls her phone.",
        key_developments=["Maya finds the recording."],
    )
    with pytest.raises(ValidationError):
        SeasonOutlineBatch(
            season_number=1,
            season_premise="A journalist investigates a disappearance.",
            arc_summary="The mystery deepens.",
            episodes=[episode, episode],
        )


def test_episode_script_requires_ordered_unique_scenes() -> None:
    scene = ScriptScene(
        scene_number=2,
        heading="INT. NEWSROOM - NIGHT",
        action="Maya listens to the recording.",
        estimated_duration_seconds=90,
    )
    with pytest.raises(ValidationError):
        EpisodeScript(
            episode_number=1,
            title="The First Clue",
            scenes=[scene, scene],
        )


@pytest.mark.anyio
async def test_mock_provider_validates_queued_structured_response() -> None:
    response = {
        "episode_number": 1,
        "title": "The First Clue",
        "synopsis": "Maya finds a cryptic recording.",
        "central_conflict": "The recording puts her at risk.",
        "hook": "Someone knows she has it.",
        "cliffhanger": "A familiar voice calls her phone.",
        "key_developments": ["Maya finds the recording."],
    }
    provider = MockTextGenerationProvider([response])
    generated = await provider.generate_structured(
        EpisodeOutline,
        "Create an outline for episode one.",
        context={"genre": "mystery"},
    )
    assert generated.episode_number == 1
    assert len(provider.requests) == 1

    with pytest.raises(RuntimeError, match="no queued response"):
        await provider.generate_structured(EpisodeOutline, "Create another outline.")
