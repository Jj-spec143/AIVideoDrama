"""Season request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


SeasonStatus = Literal["planning", "in_progress", "completed", "archived"]


class SeasonCreate(BaseModel):
    season_number: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=160)


class SeasonUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    status: SeasonStatus | None = None


class SeasonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    season_number: int
    title: str | None
    status: SeasonStatus
    created_at: datetime
    updated_at: datetime
