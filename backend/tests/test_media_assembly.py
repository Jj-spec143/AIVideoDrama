"""Integration tests for deterministic FFmpeg episode assembly."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.workflows.contracts import MediaAssemblyCommand
from app.workflows.media_assembly_activities import assemble_episode_media

from app.services.media_assembly import (
    AssemblyError,
    EpisodeAssemblyManifest,
    FFmpegAssembler,
)


@pytest.fixture
def media_tools() -> FFmpegAssembler:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("FFmpeg and ffprobe are required for media assembly tests")
    return FFmpegAssembler(timeout_seconds=60)


def create_fixture_media(directory: Path) -> tuple[tuple[Path, Path], Path]:
    clips = (directory / "clip-red.mp4", directory / "clip-blue.mp4")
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


def test_assembles_and_reassembles_manifest_with_valid_streams(
    tmp_path: Path,
    media_tools: FFmpegAssembler,
) -> None:
    clips, audio = create_fixture_media(tmp_path)
    manifest = EpisodeAssemblyManifest(
        clips=clips,
        audio=audio,
        output=tmp_path / "episode.mp4",
        width=320,
        height=240,
        expected_duration_seconds=2,
        duration_tolerance_seconds=0.25,
    )

    first = media_tools.assemble(manifest)
    assert first.output_path.is_file()
    assert first.width == 320
    assert first.height == 240
    assert first.video_codec == "h264"
    assert first.audio_codec == "aac"
    assert first.duration_seconds == pytest.approx(2, abs=0.25)
    assert not list(tmp_path.glob(".aivideodrama-assembly-*"))

    second = media_tools.assemble(manifest)
    assert second.output_path == first.output_path
    assert second.duration_seconds == pytest.approx(2, abs=0.25)
    assert second.output_path.stat().st_size > 0
    assert not list(tmp_path.glob(".aivideodrama-assembly-*"))


def test_missing_input_fails_with_clear_path(
    tmp_path: Path,
    media_tools: FFmpegAssembler,
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"fixture")
    missing_clip = tmp_path / "missing.mp4"
    manifest = EpisodeAssemblyManifest(
        clips=(missing_clip,),
        audio=audio,
        output=tmp_path / "episode.mp4",
    )

    with pytest.raises(FileNotFoundError, match=str(missing_clip)):
        media_tools.assemble(manifest)


def test_corrupt_input_preserves_diagnostics(
    tmp_path: Path,
    media_tools: FFmpegAssembler,
) -> None:
    corrupt_clip = tmp_path / "corrupt.mp4"
    corrupt_clip.write_text("not a video file", encoding="utf-8")
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"not a wave file")
    manifest = EpisodeAssemblyManifest(
        clips=(corrupt_clip,),
        audio=audio,
        output=tmp_path / "episode.mp4",
    )

    with pytest.raises(AssemblyError, match="Diagnostics retained") as error:
        media_tools.assemble(manifest)

    assert error.value.diagnostics_directory.is_dir()
    assert list(error.value.diagnostics_directory.iterdir())



@pytest.mark.asyncio
async def test_temporal_activity_runs_assembly_off_event_loop(
    tmp_path: Path,
    media_tools: FFmpegAssembler,
) -> None:
    clips, audio = create_fixture_media(tmp_path)
    command = MediaAssemblyCommand(
        clips=[str(path) for path in clips],
        audio_path=str(audio),
        output_path=str(tmp_path / "activity-episode.mp4"),
        width=320,
        height=240,
        expected_duration_seconds=2,
        duration_tolerance_seconds=0.25,
    )

    result = await assemble_episode_media(command)

    assert Path(result.output_path).is_file()
    assert result.width == 320
    assert result.height == 240
    assert result.video_codec == "h264"
    assert result.audio_codec == "aac"
    assert result.duration_seconds == pytest.approx(2, abs=0.25)
