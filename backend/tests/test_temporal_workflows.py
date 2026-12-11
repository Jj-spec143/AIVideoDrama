"""Live Temporal integration test for the M0.3 parent/child workflow proof."""

import asyncio
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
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


pytestmark = pytest.mark.skipif(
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
        return ActivityResult(
            workflow_id=command.workflow_id,
            activity_key=command.activity_key,
            result={"status": "recovered_after_worker_restart"},
        )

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
async def test_season_workflow_recovers_after_abrupt_worker_process_exit(
    tmp_path: Path,
) -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m03-process-kill-{uuid4()}"
    task_queue = f"m03-process-kill-{uuid4()}"
    marker = tmp_path / "activity-committed"
    worker_env = os.environ.copy()
    worker_env["M03_CRASH_MARKER"] = str(marker)
    backend_dir = Path(__file__).resolve().parents[1]
    worker_source = """
import asyncio
import os
from pathlib import Path

from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.workflows.activities import persist_episode_outline
from app.workflows.contracts import ActivityCommand, ActivityResult
from app.workflows.story_generation import (
    EpisodeGenerationWorkflow,
    SeasonGenerationWorkflow,
)

@activity.defn(name="persist_episode_outline")
async def persist_then_crash(command: ActivityCommand) -> ActivityResult:
    result = await persist_episode_outline(command)
    marker = Path(os.environ["M03_CRASH_MARKER"])
    if not marker.exists():
        marker.write_text("database commit completed", encoding="utf-8")
        os._exit(23)
    return result

async def main():
    client = await Client.connect(settings.temporal_address)
    worker = Worker(
        client,
        task_queue=os.environ["M03_TASK_QUEUE"],
        workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
        activities=[persist_then_crash],
    )
    await worker.run()

asyncio.run(main())
"""
    worker_env["M03_TASK_QUEUE"] = task_queue
    first_worker = subprocess.Popen(
        [sys.executable, "-c", worker_source],
        cwd=backend_dir,
        env=worker_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    second_worker: subprocess.Popen[str] | None = None
    handle = await client.start_workflow(
        SeasonGenerationWorkflow.run,
        SeasonWork(workflow_id=workflow_id, episode_numbers=[1]),
        id=workflow_id,
        task_queue=task_queue,
    )

    try:
        for _ in range(300):
            if marker.exists():
                break
            if first_worker.poll() is not None:
                stdout, stderr = first_worker.communicate()
                raise AssertionError(
                    f"First worker exited before committing: {stdout}\\n{stderr}"
                )
            await asyncio.sleep(0.1)

        assert marker.exists(), "First worker did not reach the committed side effect"
        await asyncio.to_thread(first_worker.wait, timeout=10)
        assert first_worker.returncode == 23

        second_worker = subprocess.Popen(
            [sys.executable, "-c", worker_source],
            cwd=backend_dir,
            env=worker_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = await asyncio.wait_for(handle.result(), timeout=60)
        assert result.completed == [1]
        assert result.failed == []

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
        for process in (first_worker, second_worker):
            if process is not None and process.poll() is None:
                process.terminate()
                await asyncio.to_thread(process.wait, timeout=10)
        async with SessionFactory() as session:
            await session.execute(
                delete(WorkflowActivityResult).where(
                    WorkflowActivityResult.workflow_id == workflow_id
                )
            )
            await session.commit()
