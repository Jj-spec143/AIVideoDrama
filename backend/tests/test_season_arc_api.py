"""Owner-scoped API and UUID-payload idempotency tests for season arc jobs."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.exceptions import WorkflowAlreadyStartedError

from app.core.auth import get_current_user
from app.core.temporal import get_temporal_client
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models.project import Project
from app.models.season import Season
from app.models.season import Season
from app.models.story_document import StoryDocument
from app.models.user import User
from app.workflows.contracts import SeasonArcGenerationProgress


class FakeSeasonArcHandle:
    def __init__(self, workflow_id: str, fingerprint: str) -> None:
        self.workflow_id = workflow_id
        self.fingerprint = fingerprint

    async def query(self, query):
        return SeasonArcGenerationProgress(
            workflow_id=self.workflow_id,
            status="completed",
            request_fingerprint=self.fingerprint,
            document_id="season-arc-document",
        )


class FakeSeasonArcTemporalClient:
    def __init__(self) -> None:
        self.started: dict[str, object] = {}

    async def start_workflow(
        self, workflow, command, *, id: str, task_queue: str, id_reuse_policy
    ) -> None:
        if id in self.started:
            raise WorkflowAlreadyStartedError(id, "SeasonArcGenerationWorkflow")
        self.started[id] = command

    def get_workflow_handle(self, workflow_id: str) -> FakeSeasonArcHandle:
        command = self.started[workflow_id]
        return FakeSeasonArcHandle(workflow_id, command.request_fingerprint)


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    return engine, sessions, override_session


async def seed_owner_project_bible(sessions):
    async with sessions() as session:
        owner = User(
            oidc_subject=f"season-arc-{uuid4()}",
            email=f"season-arc-{uuid4()}@example.test",
        )
        session.add(owner)
        await session.flush()
        project = Project(
            owner_id=owner.id,
            title="Glass Harbor",
            premise="A family mystery.",
            genre="Drama",
        )
        session.add(project)
        await session.flush()
        session.add(Season(project_id=project.id, season_number=1))
        assert season is not None
        session.add(
            StoryDocument(
                project_id=project.id,
                created_by_user_id=owner.id,
                scope_key="project",
                document_type="series_bible",
                version=1,
                schema_version=1,
                content_hash="a" * 64,
                payload={"title": "Glass Harbor"},
            )
        )
        await session.commit()
        await session.refresh(owner)
        await session.refresh(project)
        return owner, project


def arc_request(request_id: str, *, season_number: int = 1) -> dict[str, object]:
    return {
        "request_id": request_id,
        "version": 1,
        "season_number": season_number,
        "series_bible_version": 1,
    }


@pytest.mark.anyio
async def test_season_arc_start_is_owner_scoped_and_uuid_payload_idempotent() -> None:
    engine, sessions, override_session = await create_test_database()
    owner, project = await seed_owner_project_bible(sessions)
    temporal = FakeSeasonArcTemporalClient()

    async def current_user() -> User:
        return owner

    async def temporal_client() -> FakeSeasonArcTemporalClient:
        return temporal

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_temporal_client] = temporal_client
    request_id = str(uuid4())
    endpoint = f"/api/v1/projects/{project.id}/generation/season-arc"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            first = await client.post(endpoint, json=arc_request(request_id))
            duplicate = await client.post(endpoint, json=arc_request(request_id))
            conflict = await client.post(
                endpoint, json=arc_request(request_id, season_number=2)
            )
            progress = await client.get(
                f"/api/v1/projects/{project.id}/generation/season-arc/{request_id}"
            )

        assert first.status_code == 202
        assert first.json()["status"] == "started"
        assert duplicate.status_code == 202
        assert duplicate.json()["status"] == "already_started"
        assert conflict.status_code == 409
        assert len(temporal.started) == 1
        assert progress.status_code == 200
        assert progress.json()["status"] == "completed"
        assert progress.json()["document_id"] == "season-arc-document"
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_season_arc_start_hides_projects_owned_by_other_users() -> None:
    engine, sessions, override_session = await create_test_database()
    _, project = await seed_owner_project_bible(sessions)
    async with sessions() as session:
        other = User(
            oidc_subject=f"other-season-arc-{uuid4()}",
            email=f"other-season-arc-{uuid4()}@example.test",
        )
        session.add(other)
        await session.commit()
        await session.refresh(other)
    temporal = FakeSeasonArcTemporalClient()

    async def current_user() -> User:
        return other

    async def temporal_client() -> FakeSeasonArcTemporalClient:
        return temporal

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_temporal_client] = temporal_client
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                f"/api/v1/projects/{project.id}/generation/season-arc",
                json=arc_request(str(uuid4())),
            )
        assert response.status_code == 404
        assert temporal.started == {}
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_season_arc_plan_is_retrievable_through_story_document_api() -> None:
    engine, sessions, override_session = await create_test_database()
    owner, project = await seed_owner_project_bible(sessions)
    async with sessions() as session:
        season = await session.scalar(
            select(Season).where(
                Season.project_id == project.id,
                Season.season_number == 1,
            )
        )
        session.add(
            StoryDocument(
                project_id=project.id,
                season_id=season.id,
                created_by_user_id=owner.id,
                scope_key=f"season:{season.id}",
                document_type="season_arc_plan",
                version=1,
                schema_version=1,
                content_hash="d" * 64,
                payload={"season_number": 1, "arcs": []},
            )
        )
        await session.commit()

    async def current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(
                f"/api/v1/projects/{project.id}/story-documents",
                params={"document_type": "season_arc_plan", "season_id": str(season.id)},
            )
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["document_type"] == "season_arc_plan"
        assert response.json()[0]["payload"]["season_number"] == 1
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
