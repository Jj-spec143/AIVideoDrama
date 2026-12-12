"""Offline project synchronization contracts."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.project import ProjectUpdate


class SyncProjectOperation(BaseModel):
    operation_id: UUID
    base_version: int = Field(ge=1)
    changes: ProjectUpdate

    @model_validator(mode="after")
    def require_changes(self) -> "SyncProjectOperation":
        if not self.changes.model_fields_set:
            raise ValueError("At least one project field must be changed")
        return self


class SyncOperationResult(BaseModel):
    operation_id: UUID
    project_id: UUID
    project_version: int
    cursor: int
    replayed: bool = False


class ProjectChange(BaseModel):
    cursor: int
    project_id: UUID
    event_type: str
    base_version: int
    project_version: int
    changes: dict[str, object]
    created_at: datetime


class ProjectChangesPage(BaseModel):
    changes: list[ProjectChange]
    next_cursor: int
