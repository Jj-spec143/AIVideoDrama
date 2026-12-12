"""Project request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    premise: str | None = Field(default=None, max_length=4000)
    genre: str | None = Field(default=None, max_length=80)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    premise: str | None = Field(default=None, max_length=4000)
    genre: str | None = Field(default=None, max_length=80)


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    premise: str | None
    genre: str | None
    status: str
    version: int
    created_at: datetime
    updated_at: datetime
