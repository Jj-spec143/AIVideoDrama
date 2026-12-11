"""Add versioned project sync operations and resumable change feed.

Revision ID: 0007_project_sync
Revises: 0006_workflow_activity_results
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_project_sync"
down_revision = "0006_workflow_activity_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_table(
        "project_sync_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("applied_version", sa.Integer(), nullable=False),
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
            name="uq_project_sync_operations_owner_operation",
        ),
    )
    op.create_index(
        "ix_project_sync_operations_owner_id",
        "project_sync_operations",
        ["owner_id"],
    )
    op.create_index(
        "ix_project_sync_operations_project_id",
        "project_sync_operations",
        ["project_id"],
    )
    op.create_table(
        "project_sync_changes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_version", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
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
            "project_id",
            "project_version",
            name="uq_project_sync_changes_project_version",
        ),
    )
    op.create_index(
        "ix_project_sync_changes_owner_cursor",
        "project_sync_changes",
        ["owner_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_project_sync_changes_owner_cursor",
        table_name="project_sync_changes",
    )
    op.drop_table("project_sync_changes")
    op.drop_index(
        "ix_project_sync_operations_project_id",
        table_name="project_sync_operations",
    )
    op.drop_index(
        "ix_project_sync_operations_owner_id",
        table_name="project_sync_operations",
    )
    op.drop_table("project_sync_operations")
    op.drop_column("projects", "version")
