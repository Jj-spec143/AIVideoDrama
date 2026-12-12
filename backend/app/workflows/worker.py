"""Temporal worker process entrypoint with provider injection for story generation."""

import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.services.text_generation import TextGenerationProvider
from app.workflows.activities import persist_episode_outline
from app.workflows.series_bible_generation import SeriesBibleGenerationWorkflow
from app.workflows.season_arc_generation import SeasonArcGenerationWorkflow
from app.workflows.story_generation import (
    EpisodeGenerationWorkflow,
    SeasonGenerationWorkflow,
)
from app.workflows.story_generation_activities import StoryGenerationActivities


def build_worker(
    client: Client,
    *,
    text_provider: TextGenerationProvider | None = None,
    task_queue: str | None = None,
) -> Worker:
    """Build the worker; generation activities are enabled only with a provider."""
    workflows = [SeasonGenerationWorkflow, EpisodeGenerationWorkflow]
    activities: list[object] = [persist_episode_outline]

    if text_provider is not None:
        story_activities = StoryGenerationActivities(text_provider)
        workflows.extend([SeriesBibleGenerationWorkflow, SeasonArcGenerationWorkflow])
        activities.extend(
            [
                story_activities.generate_series_bible,
                story_activities.persist_series_bible,
                story_activities.generate_season_arc_plan,
                story_activities.persist_season_arc_plan,
            ]
        )

    return Worker(
        client,
        task_queue=task_queue or settings.temporal_task_queue,
        workflows=workflows,
        activities=activities,
    )


async def run_worker(
    text_provider: TextGenerationProvider | None = None,
) -> None:
    """Connect to Temporal and poll the story-generation task queue."""
    client = await Client.connect(settings.temporal_address)
    worker = build_worker(client, text_provider=text_provider)
    await worker.run()


if __name__ == "__main__":
    asyncio.run(run_worker())
