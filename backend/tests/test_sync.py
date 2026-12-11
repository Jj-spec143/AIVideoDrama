"""Offline project synchronization API tests."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import Project, ProjectSyncEvent, User  # noqa: F401


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    return engine, test_sessions, override_session


async def create_test_user(test_sessions, subject: str) -> User:
    async with test_sessions() as session:
        user = User(oidc_subject=subject, email=f"{subject}@example.test")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.mark.anyio
async def test_offline_project_operation_is_idempotent_and_detects_conflicts() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "sync-owner")

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post("/api/v1/projects", json={"title": "Offline Story"})
            assert created.status_code == 201
            project = created.json()
            assert project["version"] == 1

            operation = {
                "operation_id": str(uuid4()),
                "base_version": 1,
                "changes": {"title": "Offline Story — Edited"},
            }
            first = await client.post(
                f"/api/v1/sync/projects/{project['id']}/operations",
                json=operation,
            )
            assert first.status_code == 200
            assert first.json()["project_version"] == 2
            assert first.json()["replayed"] is False

            replay = await client.post(
                f"/api/v1/sync/projects/{project['id']}/operations",
                json=operation,
            )
            assert replay.status_code == 200
            assert replay.json()["cursor"] == first.json()["cursor"]
            assert replay.json()["project_version"] == 2
            assert replay.json()["replayed"] is True

            reused_key = {
                **operation,
                "base_version": 2,
            }
            rejected_reuse = await client.post(
                f"/api/v1/sync/projects/{project['id']}/operations",
                json=reused_key,
            )
            assert rejected_reuse.status_code == 409
            assert rejected_reuse.json()["detail"]["code"] == "idempotency_key_reused"

            stale = await client.post(
                f"/api/v1/sync/projects/{project['id']}/operations",
                json={
                    "operation_id": str(uuid4()),
                    "base_version": 1,
                    "changes": {"title": "Stale Offline Edit"},
                },
            )
            assert stale.status_code == 409
            assert stale.json()["detail"]["code"] == "project_version_conflict"
            assert stale.json()["detail"]["current_version"] == 2

            async with test_sessions() as session:
                events = await session.scalars(
                    select(ProjectSyncEvent).where(
                        ProjectSyncEvent.project_id == UUID(project["id"])
                    )
                )
                event_list = events.all()
                assert len(event_list) == 2
                stored = await session.get(Project, UUID(project["id"]))
                assert stored is not None
                assert stored.title == "Offline Story — Edited"
                assert stored.version == 2
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_project_change_feed_pages_and_is_owner_scoped() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "feed-owner")
    other_user = await create_test_user(test_sessions, "feed-other")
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
            created = await client.post("/api/v1/projects", json={"title": "Feed Story"})
            assert created.status_code == 201
            project_id = created.json()["id"]
            first_page = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": 0, "limit": 1},
            )
            assert first_page.status_code == 200
            assert len(first_page.json()["changes"]) == 1
            first_cursor = first_page.json()["next_cursor"]
            assert first_cursor > 0

            update = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"title": "Feed Story Updated"},
            )
            assert update.status_code == 200
            second_page = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": first_cursor, "limit": 10},
            )
            assert second_page.status_code == 200
            assert len(second_page.json()["changes"]) == 1
            assert second_page.json()["changes"][0]["event_type"] == "project.updated"
            assert second_page.json()["changes"][0]["changes"]["title"] == "Feed Story Updated"

            active_user = other_user
            hidden = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": 0},
            )
            assert hidden.status_code == 200
            assert hidden.json()["changes"] == []
            assert hidden.json()["next_cursor"] >= second_page.json()["next_cursor"]
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
