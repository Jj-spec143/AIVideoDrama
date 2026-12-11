"""Live Temporal integration test for the M0.3 parent/child workflow proof."""

import asyncio
import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.db.session import SessionFactory, engine
from app.models.workflow_activity_result import WorkflowActivityResult
from app.workflows.activities import persist_episode_outline
from app.workflows.contracts import ActivityCommand, ActivityResult, SeasonWork
from app.workflows.story_generation import (
    EpisodeGenerationWorkflow,
    SeasonGenerationWorkflow,
)



@pytest.fixture(autouse=True)
async def isolate_async_database_pool_between_tests():
    # AsyncEngine connections must not be reused across pytest event loops.
    await engine.dispose()
    yield
    await engine.dispose()
\n\npytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEMPORAL_INTEGRATION") != "1",
    reason="requires PostgreSQL and Temporal integration services",
)


@pytest.mark.asyncio
async def test_season_workflow_retries_and_persists_idempotently() -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m03-integration-{uuid4()}"
    task_queue = f"m03-integration-{uuid4()}"
    attempts: dict[int, int] = {}
    first_activity_started = asyncio.Event()
    release_first_activity = asyncio.Event()

    @activity.defn(name="persist_episode_outline")
    async def persist_with_transient_failure(command: ActivityCommand) -> ActivityResult:
        episode_number = int(command.payload["episode_number"])
        attempts[episode_number] = attempts.get(episode_number, 0) + 1

        if episode_number == 1:
            first_activity_started.set()
            await release_first_activity.wait()

        saved = await persist_episode_outline(command)
        if episode_number == 2 and attempts[episode_number] == 1:
            # Simulate a lost acknowledgement after the side effect committed.
            raise RuntimeError("simulated transient failure after persistence")
        return saved

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
        activities=[persist_with_transient_failure],
    ):
        handle = await client.start_workflow(
            SeasonGenerationWorkflow.run,
            SeasonWork(workflow_id=workflow_id, episode_numbers=[1, 2]),
            id=workflow_id,
            task_queue=task_queue,
        )

        await asyncio.wait_for(first_activity_started.wait(), timeout=20)
        progress = await handle.query(SeasonGenerationWorkflow.progress)
        assert progress.total == 2
        assert progress.completed == []

        release_first_activity.set()
        result = await asyncio.wait_for(handle.result(), timeout=40)

    assert result.completed == [1, 2]
    assert result.failed == []
    assert attempts[2] == 2

    async with SessionFactory() as session:
        rows = await session.scalars(
            select(WorkflowActivityResult).where(
                WorkflowActivityResult.workflow_id == workflow_id
            )
        )
        persisted = list(rows)
        assert len(persisted) == 2
        assert {row.activity_key for row in persisted} == {
            "episode:1:outline",
            "episode:2:outline",
        }
        await session.execute(
            delete(WorkflowActivityResult).where(
                WorkflowActivityResult.workflow_id == workflow_id
            )
        )
        await session.commit()

@pytest.mark.asyncio
async def test_season_workflow_can_be_cancelled() -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m03-cancel-{uuid4()}"
    task_queue = f"m03-cancel-{uuid4()}"
    activity_started = asyncio.Event()

    @activity.defn(name="persist_episode_outline")
    async def heartbeat_until_cancelled(command: ActivityCommand) -> ActivityResult:
        activity_started.set()
        while True:
            activity.heartbeat({"activity_key": command.activity_key})
            await asyncio.sleep(0.1)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
        activities=[heartbeat_until_cancelled],
    ):
        handle = await client.start_workflow(
            SeasonGenerationWorkflow.run,
            SeasonWork(workflow_id=workflow_id, episode_numbers=[1]),
            id=workflow_id,
            task_queue=task_queue,
        )
        await asyncio.wait_for(activity_started.wait(), timeout=20)
        await handle.cancel()

        with pytest.raises(Exception):
            await asyncio.wait_for(handle.result(), timeout=15)

        description = await handle.describe()
        assert description.status.name == "CANCELED"



@pytest.mark.asyncio
async def test_season_workflow_recovers_after_worker_shutdown() -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m03-restart-{uuid4()}"
    task_queue = f"m03-restart-{uuid4()}"
    attempts = 0
    activity_started = asyncio.Event()

    @activity.defn(name="persist_episode_outline")
    async def stop_during_first_attempt(command: ActivityCommand) -> ActivityResult:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            activity_started.set()
            await activity.wait_for_worker_shutdown()
            raise RuntimeError("simulated worker shutdown during activity")
        return await persist_episode_outline(command)

    first_worker = Worker(
        client,
        task_queue=task_queue,
        workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
        activities=[stop_during_first_attempt],
        graceful_shutdown_timeout=timedelta(seconds=2),
    )
    first_worker_task = asyncio.create_task(first_worker.run())
    handle = await client.start_workflow(
        SeasonGenerationWorkflow.run,
        SeasonWork(workflow_id=workflow_id, episode_numbers=[1]),
        id=workflow_id,
        task_queue=task_queue,
    )

    try:
        await asyncio.wait_for(activity_started.wait(), timeout=20)
        await first_worker.shutdown()
        await asyncio.wait_for(first_worker_task, timeout=10)

        async with Worker(
            client,
            task_queue=task_queue,
            workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
            activities=[stop_during_first_attempt],
        ):
            result = await asyncio.wait_for(handle.result(), timeout=40)

        assert result.completed == [1]
        assert result.failed == []
        assert attempts >= 2

        async with SessionFactory() as session:
            rows = await session.scalars(
                select(WorkflowActivityResult).where(
                    WorkflowActivityResult.workflow_id == workflow_id
                )
            )
            persisted = list(rows)
            assert len(persisted) == 1
            assert persisted[0].activity_key == "episode:1:outline"
    finally:
        if not first_worker.is_shutdown:
            await first_worker.shutdown()
        if not first_worker_task.done():
            await asyncio.wait_for(first_worker_task, timeout=10)
        async with SessionFactory() as session:
            await session.execute(
                delete(WorkflowActivityResult).where(
                    WorkflowActivityResult.workflow_id == workflow_id
                )
            )
            await session.commit()

@pytest.mark.asyncio
async def test_season_workflow_resumes_after_worker_restart() -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m03-restart-{uuid4()}"
    task_queue = f"m03-restart-{uuid4()}"
    workflows = [SeasonGenerationWorkflow, EpisodeGenerationWorkflow]

    first_worker = Worker(
        client,
        task_queue=task_queue,
        workflows=workflows,
        graceful_shutdown_timeout=timedelta(seconds=1),
    )
    first_worker_task = asyncio.create_task(first_worker.run())
    handle = await client.start_workflow(
        SeasonGenerationWorkflow.run,
        SeasonWork(workflow_id=workflow_id, episode_numbers=[1]),
        id=workflow_id,
        task_queue=task_queue,
    )

    try:
        progress = await asyncio.wait_for(
            handle.query(SeasonGenerationWorkflow.progress),
            timeout=20,
        )
        assert progress.total == 1
        assert progress.completed == []
    finally:
        await first_worker.shutdown()
        await asyncio.wait_for(first_worker_task, timeout=15)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=workflows,
        activities=[persist_episode_outline],
    ):
        result = await asyncio.wait_for(handle.result(), timeout=30)

    assert result.completed == [1]
    async with SessionFactory() as session:
        rows = await session.scalars(
            select(WorkflowActivityResult).where(
                WorkflowActivityResult.workflow_id == workflow_id
            )
        )
        persisted = list(rows)
        assert len(persisted) == 1
        await session.execute(
            delete(WorkflowActivityResult).where(
                WorkflowActivityResult.workflow_id == workflow_id
            )
        )
        await session.commit()

