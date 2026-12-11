"""Project offline-sync request and response schemas."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProjectSyncOperationWrite(BaseModel):
    operation_id: UUID
    project_id: UUID
    base_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=160)
    premise: str | None = Field(default=None, max_length=4000)
    genre: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def require_a_valid_change(self) -> ProjectSyncOperationWrite:
        changed_fields = {"title", "premise", "genre"} & self.model_fields_set
        if not changed_fields:
            raise ValueError("At least one project field must be changed")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Project title cannot be null")
        return self


class ProjectSyncOperationRead(BaseModel):
    operation_id: UUID
    status: Literal["applied", "replayed"]
    applied_version: int


class ProjectSyncChangeRead(BaseModel):
    cursor: int
    project_id: UUID
    version: int
    snapshot: dict[str, object]


class ProjectSyncChangesRead(BaseModel):
    changes: list[ProjectSyncChangeRead]
    next_cursor: int
