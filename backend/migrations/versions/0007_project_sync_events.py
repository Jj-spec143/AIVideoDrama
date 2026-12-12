"""Add project versions and idempotent offline sync change feed.

Revision ID: 0007_project_sync_events
Revises: 0006_workflow_activity_results
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_project_sync_events"
down_revision = "0006_workflow_activity_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_table(
        "project_sync_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("project_version", sa.Integer(), nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_id",
            "operation_id",
            name="uq_project_sync_events_owner_operation",
        ),
    )
    op.create_index(
        "ix_project_sync_events_owner_cursor",
        "project_sync_events",
        ["owner_id", "id"],
    )
    op.create_index(
        "ix_project_sync_events_project_version",
        "project_sync_events",
        ["project_id", "project_version"],
    )


def downgrade() -> None:
    op.drop_index("ix_project_sync_events_project_version", table_name="project_sync_events")
    op.drop_index("ix_project_sync_events_owner_cursor", table_name="project_sync_events")
    op.drop_table("project_sync_events")
    op.drop_column("projects", "version")
