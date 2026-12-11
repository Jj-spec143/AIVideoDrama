"""Live Temporal integration test for FFmpeg episode assembly."""

import asyncio
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.workflows.contracts import (
    EpisodeMediaAssemblyCommand,
    EpisodeMediaAssemblyResult,
)
from app.workflows.media_assembly import EpisodeMediaAssemblyWorkflow
from app.workflows.media_assembly_activities import assemble_episode_media


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEMPORAL_INTEGRATION") != "1",
    reason="requires Temporal integration service and FFmpeg",
)


def _create_clip(path: Path, color: str) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=320x240:r=24:d=0.6",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )


def _create_audio(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1.2",
            "-c:a",
            "pcm_s16le",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.asyncio
async def test_temporal_worker_assembles_and_validates_episode_media(
    tmp_path: Path,
) -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m04-media-assembly-{uuid4()}"
    task_queue = f"m04-media-assembly-{uuid4()}"
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    audio = tmp_path / "soundtrack.wav"
    output = tmp_path / "episode.mp4"
    _create_clip(first, "red")
    _create_clip(second, "blue")
    _create_audio(audio)

    command = EpisodeMediaAssemblyCommand(
        clips=[str(first), str(second)],
        output=str(output),
        audio=str(audio),
        width=320,
        height=240,
        frame_rate=24,
        validation_tolerance_seconds=0.25,
    )

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[EpisodeMediaAssemblyWorkflow],
        activities=[assemble_episode_media],
    ):
        handle = await client.start_workflow(
            EpisodeMediaAssemblyWorkflow.run,
            command,
            id=workflow_id,
            task_queue=task_queue,
        )
        result = await asyncio.wait_for(handle.result(), timeout=120)

    assert isinstance(result, EpisodeMediaAssemblyResult)
    assert output.is_file()
    assert result.output == str(output.resolve())
    assert result.width == 320
    assert result.height == 240
    assert result.video_codec == "h264"
    assert result.audio_codec == "aac"
    assert 1.0 <= result.duration_seconds <= 1.4
