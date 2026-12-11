"""Project, season, and episode API tests using isolated SQLite."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import AuditEvent, Episode, Project, Season, User  # noqa: F401


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    return engine, test_sessions, override_session


async def create_test_user(test_sessions, subject: str = "test-owner") -> User:
    async with test_sessions() as session:
        user = User(oidc_subject=subject, email=f"{subject}@example.test")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.mark.anyio
async def test_project_create_list_and_get() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions)

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={
                    "title": "The Last Signal",
                    "premise": "A mystery drama",
                    "genre": "Mystery",
                },
            )
            assert created.status_code == 201
            project = created.json()
            assert project["title"] == "The Last Signal"
            assert project["status"] == "draft"

            listed = await client.get("/api/v1/projects")
            assert listed.status_code == 200
            assert len(listed.json()) == 1

            fetched = await client.get(f"/api/v1/projects/{project['id']}")
            assert fetched.status_code == 200
            assert fetched.json()["id"] == project["id"]

            updated = await client.patch(
                f"/api/v1/projects/{project['id']}",
                json={"title": "The Last Signal — Revised"},
            )
            assert updated.status_code == 200
            assert updated.json()["title"] == "The Last Signal — Revised"

            archived = await client.post(f"/api/v1/projects/{project['id']}/archive")
            assert archived.status_code == 200
            assert archived.json()["status"] == "archived"

            async with test_sessions() as session:
                actions = await session.scalars(
                    select(AuditEvent.action).order_by(AuditEvent.created_at, AuditEvent.action)
                )
                assert set(actions.all()) == {
                    "project.created",
                    "project.updated",
                    "project.archived",
                }

            missing = await client.get(
                "/api/v1/projects/00000000-0000-0000-0000-000000000001"
            )
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_projects_are_private_to_their_owner() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "owner-one")
    other_user = await create_test_user(test_sessions, "owner-two")
    active_user = owner

    async def override_current_user() -> User:
        return active_user

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Private Story"},
            )
            assert created.status_code == 201
            project_id = created.json()["id"]

            active_user = other_user
            listed = await client.get("/api/v1/projects")
            assert listed.status_code == 200
            assert listed.json() == []

            hidden_project = await client.get(f"/api/v1/projects/{project_id}")
            assert hidden_project.status_code == 404
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_project_endpoints_require_authentication() -> None:
    engine, _, override_session = await create_test_database()
    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/projects")
            assert response.status_code == 401
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_season_and_episode_numbering() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions)

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            project_response = await client.post(
                "/api/v1/projects",
                json={"title": "A Hundred Twenty"},
            )
            assert project_response.status_code == 201
            project_id = project_response.json()["id"]

            season_response = await client.post(
                f"/api/v1/projects/{project_id}/seasons",
                json={"season_number": 1, "title": "Season One"},
            )
            assert season_response.status_code == 201
            season_id = season_response.json()["id"]

            duplicate_season = await client.post(
                f"/api/v1/projects/{project_id}/seasons",
                json={"season_number": 1},
            )
            assert duplicate_season.status_code == 409

            episode_response = await client.post(
                f"/api/v1/seasons/{season_id}/episodes",
                json={"episode_number": 1, "title": "The Beginning"},
            )
            assert episode_response.status_code == 201
            episode = episode_response.json()
            assert episode["target_duration_seconds"] == 180
            assert episode["status"] == "planned"

            duplicate_episode = await client.post(
                f"/api/v1/seasons/{season_id}/episodes",
                json={"episode_number": 1},
            )
            assert duplicate_episode.status_code == 409

            invalid_episode = await client.post(
                f"/api/v1/seasons/{season_id}/episodes",
                json={"episode_number": 121},
            )
            assert invalid_episode.status_code == 422

            listed = await client.get(f"/api/v1/seasons/{season_id}/episodes")
            assert listed.status_code == 200
            assert [item["episode_number"] for item in listed.json()] == [1]

            updated = await client.patch(
                f"/api/v1/episodes/{episode['id']}",
                json={"status": "script_ready"},
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == "script_ready"

            async with test_sessions() as session:
                actions = await session.scalars(select(AuditEvent.action))
                assert {
                    "project.created",
                    "season.created",
                    "episode.created",
                    "episode.updated",
                }.issubset(set(actions.all()))
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
