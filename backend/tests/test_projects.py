"""Project API tests using an isolated SQLite database."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import Project, User  # noqa: F401


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    return engine, test_sessions, override_session


@pytest.mark.anyio
async def test_project_create_list_and_get() -> None:
    engine, test_sessions, override_session = await create_test_database()
    async with test_sessions() as session:
        owner = User(oidc_subject="test-owner", email="owner@example.test")
        session.add(owner)
        await session.commit()
        await session.refresh(owner)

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
    async with test_sessions() as session:
        owner = User(oidc_subject="owner-one")
        other_user = User(oidc_subject="owner-two")
        session.add_all([owner, other_user])
        await session.commit()
        await session.refresh(owner)
        await session.refresh(other_user)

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
