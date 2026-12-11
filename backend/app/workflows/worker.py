"""Temporal worker process entrypoint."""

import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.workflows.activities import persist_episode_outline
from app.workflows.media_assembly import EpisodeMediaAssemblyWorkflow
from app.workflows.media_assembly_activities import assemble_episode_media
from app.workflows.story_generation import (
    EpisodeGenerationWorkflow,
    SeasonGenerationWorkflow,
)


async def run_worker() -> None:
    """Connect to Temporal and poll the story-generation task queue."""
    client = await Client.connect(settings.temporal_address)
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[
            SeasonGenerationWorkflow,
            EpisodeGenerationWorkflow,
            EpisodeMediaAssemblyWorkflow,
        ],
        activities=[persist_episode_outline, assemble_episode_media],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(run_worker())
