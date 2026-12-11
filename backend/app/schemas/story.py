"""Structured story bible, season outline, and episode script schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CharacterRole = Literal["protagonist", "antagonist", "supporting", "recurring"]
RelationshipType = Literal[
    "family",
    "romantic",
    "friendship",
    "professional",
    "rivalry",
    "mentor",
    "other",
]


class StorySchema(BaseModel):
    """Base for versioned, strict story-generation payloads."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CharacterProfile(StorySchema):
    character_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    role: CharacterRole
    biography: str = Field(min_length=1, max_length=4000)
    personality: list[str] = Field(default_factory=list, max_length=20)
    motivation: str = Field(min_length=1, max_length=1000)
    appearance: str | None = Field(default=None, max_length=2000)
    voice_notes: str | None = Field(default=None, max_length=1000)


class CharacterRelationship(StorySchema):
    character_a_id: str = Field(min_length=1, max_length=80)
    character_b_id: str = Field(min_length=1, max_length=80)
    relationship: RelationshipType
    description: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def distinct_characters(self) -> "CharacterRelationship":
        if self.character_a_id == self.character_b_id:
            raise ValueError("A character cannot have a relationship with itself")
        return self


class StoryLocation(StorySchema):
    location_id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1500)


class SeriesBible(StorySchema):
    schema_version: Literal[1] = 1
    title: str = Field(min_length=1, max_length=160)
    logline: str = Field(min_length=1, max_length=500)
    premise: str = Field(min_length=1, max_length=4000)
    genre: str = Field(min_length=1, max_length=80)
    tone: str = Field(min_length=1, max_length=500)
    target_audience: str = Field(min_length=1, max_length=200)
    language: str = Field(default="en", min_length=2, max_length=20)
    themes: list[str] = Field(default_factory=list, max_length=20)
    content_boundaries: list[str] = Field(default_factory=list, max_length=30)
    world_rules: list[str] = Field(default_factory=list, max_length=50)
    locations: list[StoryLocation] = Field(default_factory=list, max_length=100)
    characters: list[CharacterProfile] = Field(min_length=1, max_length=100)
    relationships: list[CharacterRelationship] = Field(default_factory=list, max_length=300)

    @model_validator(mode="after")
    def validate_character_references(self) -> "SeriesBible":
        character_ids = [character.character_id for character in self.characters]
        if len(character_ids) != len(set(character_ids)):
            raise ValueError("Character IDs must be unique")
        known_ids = set(character_ids)
        for relationship in self.relationships:
            if not {
                relationship.character_a_id,
                relationship.character_b_id,
            }.issubset(known_ids):
                raise ValueError("Relationship references an unknown character")
        return self


class EpisodeOutline(StorySchema):
    episode_number: int = Field(ge=1, le=120)
    title: str = Field(min_length=1, max_length=160)
    synopsis: str = Field(min_length=1, max_length=2000)
    central_conflict: str = Field(min_length=1, max_length=1000)
    hook: str = Field(min_length=1, max_length=500)
    cliffhanger: str = Field(min_length=1, max_length=500)
    key_developments: list[str] = Field(min_length=1, max_length=12)
    character_ids: list[str] = Field(default_factory=list, max_length=30)
    location_ids: list[str] = Field(default_factory=list, max_length=20)
    target_duration_seconds: int = Field(default=180, ge=30, le=600)


class SeasonOutlineBatch(StorySchema):
    schema_version: Literal[1] = 1
    season_number: int = Field(ge=1, le=100)
    season_premise: str = Field(min_length=1, max_length=4000)
    arc_summary: str = Field(min_length=1, max_length=4000)
    episodes: list[EpisodeOutline] = Field(min_length=1, max_length=120)

    @field_validator("episodes")
    @classmethod
    def unique_episode_numbers(
        cls,
        episodes: list[EpisodeOutline],
    ) -> list[EpisodeOutline]:
        numbers = [episode.episode_number for episode in episodes]
        if len(numbers) != len(set(numbers)):
            raise ValueError("Episode numbers must be unique within a season")
        return episodes


class DialogueLine(StorySchema):
    speaker_character_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    delivery: str | None = Field(default=None, max_length=300)


class ScriptScene(StorySchema):
    scene_number: int = Field(ge=1, le=100)
    heading: str = Field(min_length=1, max_length=200)
    location_id: str | None = Field(default=None, max_length=80)
    time_of_day: str | None = Field(default=None, max_length=40)
    action: str = Field(min_length=1, max_length=5000)
    dialogue: list[DialogueLine] = Field(default_factory=list, max_length=100)
    character_ids: list[str] = Field(default_factory=list, max_length=30)
    estimated_duration_seconds: int = Field(ge=1, le=600)


class EpisodeScript(StorySchema):
    schema_version: Literal[1] = 1
    episode_number: int = Field(ge=1, le=120)
    script_version: int = Field(default=1, ge=1)
    title: str = Field(min_length=1, max_length=160)
    scenes: list[ScriptScene] = Field(min_length=1, max_length=100)
    target_duration_seconds: int = Field(default=180, ge=30, le=600)
    notes: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("scenes")
    @classmethod
    def sequential_scene_numbers(cls, scenes: list[ScriptScene]) -> list[ScriptScene]:
        numbers = [scene.scene_number for scene in scenes]
        if len(numbers) != len(set(numbers)):
            raise ValueError("Scene numbers must be unique within an episode")
        if numbers != sorted(numbers):
            raise ValueError("Scenes must be ordered by scene number")
        return scenes
