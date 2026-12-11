"""Live Temporal integration test for the FFmpeg assembly workflow."""

import asyncio
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from app.core.config import settings
from app.workflows.contracts import MediaAssemblyCommand, MediaAssemblyResult
from app.workflows.media_assembly_activities import assemble_episode_media
from app.workflows.media_assembly import EpisodeMediaAssemblyWorkflow


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEMPORAL_INTEGRATION") != "1",
    reason="requires the Temporal integration service and FFmpeg",
)


def create_fixture_media(directory: Path) -> tuple[list[Path], Path]:
    clips = [directory / "clip-red.mp4", directory / "clip-blue.mp4"]
    for color, clip in zip(("red", "blue"), clips, strict=True):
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
                f"color=c={color}:s=160x120:r=24:d=1",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(clip),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )

    audio = directory / "fixture.wav"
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
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:a",
            "pcm_s16le",
            str(audio),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return clips, audio


@pytest.mark.asyncio
async def test_temporal_worker_assembles_and_validates_episode_media(
    tmp_path: Path,
) -> None:
    client = await Client.connect(settings.temporal_address)
    workflow_id = f"m04-media-assembly-{uuid4()}"
    task_queue = f"m04-media-assembly-{uuid4()}"
    clips, audio = create_fixture_media(tmp_path)
    output = tmp_path / "assembled-episode.mp4"
    command = MediaAssemblyCommand(
        clips=[str(path) for path in clips],
        audio_path=str(audio),
        output_path=str(output),
        width=320,
        height=240,
        expected_duration_seconds=2,
        duration_tolerance_seconds=0.25,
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

    assert isinstance(result, MediaAssemblyResult)
    assert output.is_file()
    assert result.output_path == str(output.resolve())
    assert result.duration_seconds == pytest.approx(2, abs=0.25)
    assert (result.width, result.height) == (320, 240)
    assert result.video_codec == "h264"
    assert result.audio_codec == "aac"
