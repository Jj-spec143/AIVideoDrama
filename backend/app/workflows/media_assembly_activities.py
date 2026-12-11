"""Temporal activity that runs and validates FFmpeg episode assembly."""

import asyncio
from pathlib import Path

from temporalio import activity

from app.services.media_assembly import EpisodeAssemblyManifest, FFmpegAssembler
from app.workflows.contracts import MediaAssemblyCommand, MediaAssemblyResult


@activity.defn(name="assemble_episode_media")
async def assemble_episode_media(command: MediaAssemblyCommand) -> MediaAssemblyResult:
    """Assemble one episode off the worker event loop and return validated metadata."""
    manifest = EpisodeAssemblyManifest(
        clips=tuple(Path(path) for path in command.clips),
        audio=Path(command.audio_path),
        output=Path(command.output_path),
        width=command.width,
        height=command.height,
        frame_rate=command.frame_rate,
        expected_duration_seconds=command.expected_duration_seconds,
        duration_tolerance_seconds=command.duration_tolerance_seconds,
    )
    result = await asyncio.to_thread(FFmpegAssembler().assemble, manifest)
    return MediaAssemblyResult(
        output_path=str(result.output_path),
        duration_seconds=result.duration_seconds,
        width=result.width,
        height=result.height,
        video_codec=result.video_codec,
        audio_codec=result.audio_codec,
    )
