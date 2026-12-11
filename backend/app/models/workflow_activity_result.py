"""Idempotent persistence for Temporal activity side effects."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON, Uuid

from app.db.base import Base

ActivityResultPayload = JSON().with_variant(JSONB(), "postgresql")


class WorkflowActivityResult(Base):
    """One durable result per workflow/activity idempotency key."""

    __tablename__ = "workflow_activity_results"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id",
            "activity_key",
            name="uq_workflow_activity_results_workflow_key",
        ),
        Index("ix_workflow_activity_results_created", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    workflow_id: Mapped[str] = mapped_column(String(255), nullable=False)
    activity_key: Mapped[str] = mapped_column(String(255), nullable=False)
    result: Mapped[dict[str, object]] = mapped_column(ActivityResultPayload, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
