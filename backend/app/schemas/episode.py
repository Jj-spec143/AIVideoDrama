"""Episode request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


EpisodeStatus = Literal[
    "planned",
    "outline_ready",
    "script_ready",
    "approved",
    "in_production",
    "completed",
    "failed",
]


class EpisodeCreate(BaseModel):
    episode_number: int = Field(ge=1, le=120)
    title: str | None = Field(default=None, max_length=160)
    target_duration_seconds: int = Field(default=180, ge=30, le=600)


class EpisodeUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    status: EpisodeStatus | None = None
    target_duration_seconds: int | None = Field(default=None, ge=30, le=600)


class EpisodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    season_id: UUID
    episode_number: int
    title: str | None
    status: EpisodeStatus
    target_duration_seconds: int
    created_at: datetime
    updated_at: datetime
