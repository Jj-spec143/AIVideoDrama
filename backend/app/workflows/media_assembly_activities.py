"""Temporal activity adapter for the deterministic FFmpeg assembler."""

import asyncio
from pathlib import Path

from temporalio import activity

from app.services.media_assembly import (
    EpisodeAssemblyManifest,
    assemble_episode,
)
from app.workflows.contracts import (
    EpisodeMediaAssemblyCommand,
    EpisodeMediaAssemblyResult,
)


@activity.defn(name="assemble_episode_media")
async def assemble_episode_media(
    command: EpisodeMediaAssemblyCommand,
) -> EpisodeMediaAssemblyResult:
    """Run FFmpeg outside the worker event loop and return validated metadata."""
    manifest = EpisodeAssemblyManifest(
        clips=[Path(path) for path in command.clips],
        output=Path(command.output),
        audio=Path(command.audio) if command.audio is not None else None,
        width=command.width,
        height=command.height,
        frame_rate=command.frame_rate,
        validation_tolerance_seconds=command.validation_tolerance_seconds,
    )
    result = await asyncio.to_thread(assemble_episode, manifest)
    return EpisodeMediaAssemblyResult(
        output=str(result.output),
        duration_seconds=result.duration_seconds,
        width=result.width,
        height=result.height,
        video_codec=result.video_codec,
        audio_codec=result.audio_codec,
    )
