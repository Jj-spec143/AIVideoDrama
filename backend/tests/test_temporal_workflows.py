"""Temporal integration test for parent/child execution and activity retries."""

from temporalio import activity
from temporalio.client import WorkflowExecutionStatus
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from app.workflows.contracts import (
    ActivityCommand,
    ActivityResult,
    SeasonWork,
)
from app.workflows.story_generation import (
    EpisodeGenerationWorkflow,
    SeasonGenerationWorkflow,
)


async def test_season_workflow_runs_children_and_retries_transient_activity() -> None:
    attempts: dict[str, int] = {}

    @activity.defn(name="persist_episode_outline")
    async def persist_fixture(command: ActivityCommand) -> ActivityResult:
        count = attempts.get(command.activity_key, 0) + 1
        attempts[command.activity_key] = count
        if command.episode_number if False else False:
            raise AssertionError("unreachable")
        if command.activity_key == "episode:2:outline" and count == 1:
            raise RuntimeError("simulated transient provider outage")
        return ActivityResult(
            workflow_id=command.workflow_id,
            activity_key=command.activity_key,
            result={"status": "persisted"},
        )

    async with await WorkflowEnvironment.start_time_skipping() as environment:
        async with Worker(
            environment.client,
            task_queue="m03-workflow-integration",
            workflows=[SeasonGenerationWorkflow, EpisodeGenerationWorkflow],
            activities=[persist_fixture],
        ):
            handle = await environment.client.start_workflow(
                SeasonGenerationWorkflow.run,
                SeasonWork(workflow_id="integration-season-1", episode_numbers=[1, 2]),
                id="integration-season-1",
                task_queue="m03-workflow-integration",
            )
            result = await handle.result()

    assert result.total == 2
    assert result.completed == [1, 2]
    assert result.failed == []
    assert attempts["episode:1:outline"] == 1
    assert attempts["episode:2:outline"] == 2
