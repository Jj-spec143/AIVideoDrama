"""Allow immutable season arc plan story documents.

Revision ID: 0007_season_arc_plan_document
Revises: 0006_workflow_activity_results
"""

from alembic import op

revision = "0007_season_arc_plan_document"
down_revision = "0006_workflow_activity_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_story_documents_document_type",
        "story_documents",
        type_="check",
    )
    op.create_check_constraint(
        "ck_story_documents_document_type",
        "story_documents",
        "document_type IN ('series_bible', 'season_arc_plan', 'season_outline', 'episode_script')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_story_documents_document_type",
        "story_documents",
        type_="check",
    )
    op.create_check_constraint(
        "ck_story_documents_document_type",
        "story_documents",
        "document_type IN ('series_bible', 'season_outline', 'episode_script')",
    )
