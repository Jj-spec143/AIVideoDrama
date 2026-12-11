"""Persist idempotent Temporal activity results.

Revision ID: 0006_workflow_activity_results
Revises: 0005_story_documents
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_workflow_activity_results"
down_revision = "0005_story_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workflow_activity_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_id", sa.String(length=255), nullable=False),
        sa.Column("activity_key", sa.String(length=255), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workflow_id",
            "activity_key",
            name="uq_workflow_activity_results_workflow_key",
        ),
    )
    op.create_index(
        "ix_workflow_activity_results_created",
        "workflow_activity_results",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_workflow_activity_results_created", table_name="workflow_activity_results"
    )
    op.drop_table("workflow_activity_results")
