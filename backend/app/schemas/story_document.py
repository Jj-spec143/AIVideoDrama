"""API schemas for append-only story document versions."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

StoryDocumentType = Literal["series_bible", "season_arc_plan", "season_outline", "episode_script"]


class StoryDocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: StoryDocumentType
    version: int = Field(ge=1)
    schema_version: int = Field(ge=1)
    season_id: UUID | None = None
    episode_id: UUID | None = None
    payload: dict[str, Any]


class StoryDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    season_id: UUID | None
    episode_id: UUID | None
    created_by_user_id: UUID
    document_type: StoryDocumentType
    version: int
    schema_version: int
    content_hash: str
    payload: dict[str, Any]
