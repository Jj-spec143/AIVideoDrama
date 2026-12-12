"""Input contracts for hierarchical season generation."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.story import StorySchema


class DramaBrief(StorySchema):
    title: str = Field(min_length=1, max_length=160)
    premise: str = Field(min_length=1, max_length=4000)
    genre: str = Field(min_length=1, max_length=80)
    tone: str = Field(min_length=1, max_length=500)
    target_audience: str = Field(min_length=1, max_length=200)
    language: str = Field(default="en", min_length=2, max_length=20)
    themes: list[str] = Field(default_factory=list, max_length=20)
    content_boundaries: list[str] = Field(default_factory=list, max_length=30)


class SeasonArc(StorySchema):
    arc_number: int = Field(ge=1, le=12)
    episode_start: int = Field(ge=1, le=120)
    episode_end: int = Field(ge=1, le=120)
    narrative_function: str = Field(min_length=1, max_length=500)
    major_turning_point: str = Field(min_length=1, max_length=1000)
    continuity_constraints: list[str] = Field(default_factory=list, max_length=20)


class SeasonArcPlan(StorySchema):
    season_number: int = Field(ge=1, le=100)
    season_premise: str = Field(min_length=1, max_length=4000)
    beginning: str = Field(min_length=1, max_length=2000)
    middle: str = Field(min_length=1, max_length=2000)
    finale: str = Field(min_length=1, max_length=2000)
    arcs: list[SeasonArc] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_arc_coverage(self) -> "SeasonArcPlan":
        ordered = sorted(self.arcs, key=lambda arc: arc.episode_start)
        expected_start = 1
        for arc in ordered:
            if arc.episode_start != expected_start:
                raise ValueError("Season arcs must cover episodes 1-120 without gaps or overlaps")
            if arc.episode_end < arc.episode_start:
                raise ValueError("Season arc end must not precede its start")
            expected_start = arc.episode_end + 1
        if expected_start != 121:
            raise ValueError("Season arcs must cover all 120 episodes")
        return self



class SeriesBibleGenerationRequest(StorySchema):
    request_id: UUID
    version: int = Field(ge=1)
    brief: DramaBrief


class SeriesBibleGenerationAccepted(StorySchema):
    workflow_id: str
    version: int
    status: Literal["started", "already_started"]



class SeriesBibleGenerationProgressResponse(StorySchema):
    workflow_id: str
    status: str
    document_id: str | None = None


class SeasonArcGenerationRequest(StorySchema):
    request_id: UUID
    version: int = Field(ge=1)
    season_number: int = Field(ge=1, le=100)
    series_bible_version: int = Field(ge=1)


class SeasonArcGenerationAccepted(StorySchema):
    workflow_id: str
    version: int
    status: Literal["started", "already_started"]


class SeasonArcGenerationProgressResponse(StorySchema):
    workflow_id: str
    status: str
    request_fingerprint: str
    document_id: str | None = None
    version: int | None = None
    content_hash: str | None = None
