"""Live Temporal integration test for durable season arc generation."""

import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from temporalio.client import Client

from app.core.config import settings
from app.db.session import SessionFactory, engine
from app.models.audit_event import AuditEvent
from app.models.project import Project
from app.models.season import Season
from app.models.story_document import StoryDocument
from app.models.user import User
from app.services.mock_text_provider import MockTextGenerationProvider
from app.workflows.contracts import PersistSeasonArcPlanCommand, SeasonArcGenerationCommand
from app.workflows.season_arc_generation import SeasonArcGenerationWorkflow
from app.workflows.story_generation_activities import StoryGenerationActivities
from app.workflows.worker import build_worker

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEMPORAL_INTEGRATION") != "1",
    reason="requires PostgreSQL and Temporal integration services",
)


@pytest.fixture(autouse=True)
async def isolate_async_database_pool_between_tests():
    await engine.dispose()
    yield
    await engine.dispose()


def bible_fixture() -> dict[str, object]:
    return {
        "title": "Glass Harbor",
        "logline": "A family uncovers a decades-old secret.",
        "premise": "A coastal family investigates a disappearance.",
        "genre": "Mystery drama",
        "tone": "Atmospheric and character-driven",
        "target_audience": "Adult",
        "language": "en",
        "themes": ["family", "truth"],
        "content_boundaries": ["non-graphic violence"],
        "world_rules": ["The harbor records every incoming vessel."],
        "locations": [],
        "characters": [
            {
                "character_id": "mara",
                "name": "Mara",
                "role": "protagonist",
                "biography": "A determined local journalist.",
                "personality": ["curious"],
                "motivation": "Find the truth.",
            }
        ],
        "relationships": [],
    }


class TransientOnceMockProvider(MockTextGenerationProvider):
    """Fail the first request once, then return deterministic fixtures."""

    def __init__(self, response: dict[str, object]) -> None:
        super().__init__([response, response])
        self.attempts = 0

    async def generate_structured(self, output_schema, prompt, *, context=None):
        self.attempts += 1
        if self.attempts == 1:
            raise RuntimeError("temporary provider outage")
        return await super().generate_structured(
            output_schema,
            prompt,
            context=context,
        )


def arc_plan_fixture() -> dict[str, object]:
    return {
        "season_number": 1,
        "season_premise": "A family uncovers a buried secret.",
        "beginning": "The mystery begins.",
        "middle": "The stakes escalate.",
        "finale": "The truth comes to light.",
        "arcs": [
            {
                "arc_number": index + 1,
                "episode_start": index * 10 + 1,
                "episode_end": (index + 1) * 10,
                "narrative_function": f"Arc {index + 1} develops the mystery.",
                "major_turning_point": f"Arc {index + 1} changes the stakes.",
                "continuity_constraints": [],
            }
            for index in range(12)
        ],
    }


@pytest.mark.asyncio
async def test_season_arc_workflow_persists_identical_replays_once() -> None:
    owner_id = project_id = None
    async with SessionFactory() as session:
        owner = User(
            oidc_subject=f"season-arc-integration-{uuid4()}",
            email=f"season-arc-integration-{uuid4()}@example.test",
        )
        session.add(owner)
        await session.flush()
        project = Project(
            owner_id=owner.id,
            title="Glass Harbor",
            premise="A coastal family investigates a disappearance.",
            genre="Mystery drama",
        )
        session.add(project)
        await session.flush()
        session.add(Season(project_id=project.id, season_number=1))
        bible = StoryDocument(
            project_id=project.id,
            created_by_user_id=owner.id,
            scope_key="project",
            document_type="series_bible",
            version=1,
            schema_version=1,
            content_hash="b" * 64,
            payload=bible_fixture(),
        )
        session.add(bible)
        await session.commit()
        owner_id, project_id = owner.id, project.id

    plan = arc_plan_fixture()
    provider = TransientOnceMockProvider(plan)
    client = await Client.connect(settings.temporal_address)
    task_queue = f"season-arc-{uuid4()}"
    command = SeasonArcGenerationCommand(
        project_id=str(project_id),
        owner_user_id=str(owner_id),
        season_number=1,
        version=1,
        series_bible_version=1,
        request_fingerprint="c" * 64,
    )
    try:
        async with build_worker(
            client,
            text_provider=provider,
            task_queue=task_queue,
        ):
            first = await client.start_workflow(
                SeasonArcGenerationWorkflow.run,
                command,
                id=f"season-arc-first-{uuid4()}",
                task_queue=task_queue,
            )
            first_result = await asyncio.wait_for(first.result(), timeout=60)
            second = await client.start_workflow(
                SeasonArcGenerationWorkflow.run,
                command,
                id=f"season-arc-replay-{uuid4()}",
                task_queue=task_queue,
            )
            second_result = await asyncio.wait_for(second.result(), timeout=60)
            progress = await second.query(SeasonArcGenerationWorkflow.progress)

        assert first_result.document_id == second_result.document_id
        assert first_result.content_hash == second_result.content_hash
        assert first_result.version == 1
        assert provider.attempts == 3
        assert progress.status == "completed"
        assert progress.document_id == first_result.document_id

        async with SessionFactory() as session:
            documents = list(
                await session.scalars(
                    select(StoryDocument).where(
                        StoryDocument.project_id == project_id,
                        StoryDocument.document_type == "season_arc_plan",
                    )
                )
            )
            audit_events = list(
                await session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.project_id == project_id,
                        AuditEvent.action == "story_document.version_created",
                    )
                )
            )
            assert len(documents) == 1
            assert len(documents[0].content_hash) == 64
            assert len(documents[0].payload["arcs"]) == 12
            assert len(audit_events) == 1

        conflicting_plan = dict(plan)
        conflicting_plan["season_premise"] = "A conflicting premise for the same version."
        persistence = StoryGenerationActivities(MockTextGenerationProvider([]))
        with pytest.raises(ValueError, match="different content"):
            await persistence.persist_season_arc_plan(
                PersistSeasonArcPlanCommand(
                    project_id=str(project_id),
                    owner_user_id=str(owner_id),
                    season_number=1,
                    version=1,
                    series_bible_version=1,
                    payload=conflicting_plan,
                )
            )
    finally:
        async with SessionFactory() as session:
            await session.execute(delete(AuditEvent).where(AuditEvent.project_id == project_id))
            await session.execute(
                delete(StoryDocument).where(StoryDocument.project_id == project_id)
            )
            await session.execute(delete(Project).where(Project.id == project_id))
            await session.execute(delete(User).where(User.id == owner_id))
            await session.commit()
