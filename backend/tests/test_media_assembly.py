"""FFmpeg media assembly integration tests using generated synthetic fixtures."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import app.services.media_assembly as media_assembly
from app.services.media_assembly import (
    EpisodeAssemblyManifest,
    MediaAssemblyError,
    assemble_episode,
)

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="requires ffmpeg and ffprobe",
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
    )


def test_assembles_ordered_clips_and_audio_and_cleans_successful_workspace(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    audio = tmp_path / "soundtrack.wav"
    output = tmp_path / "episode.mp4"
    _create_clip(first, "red")
    _create_clip(second, "blue")
    _create_audio(audio)

    manifest = EpisodeAssemblyManifest(
        clips=[first, second],
        audio=audio,
        output=output,
        width=320,
        height=240,
        frame_rate=24,
    )
    result = assemble_episode(manifest)

    assert result.output == output.resolve()
    assert result.width == 320
    assert result.height == 240
    assert result.video_codec == "h264"
    assert result.audio_codec == "aac"
    assert 1.0 <= result.duration_seconds <= 1.4
    assert output.is_file()
    assert not list(tmp_path.glob(".episode.assembly-*"))

    # Re-running the same manifest must produce another valid output.
    second_result = assemble_episode(manifest)
    assert second_result.output == output.resolve()
    assert second_result.duration_seconds == pytest.approx(
        result.duration_seconds, abs=0.1
    )
    assert not list(tmp_path.glob(".episode.assembly-*"))


def test_missing_input_fails_with_clear_error(tmp_path: Path) -> None:
    manifest = EpisodeAssemblyManifest(
        clips=[tmp_path / "missing.mp4"],
        output=tmp_path / "episode.mp4",
    )

    with pytest.raises(MediaAssemblyError, match="does not exist"):
        assemble_episode(manifest)


def test_corrupt_input_fails_before_creating_intermediate_workspace(
    tmp_path: Path,
) -> None:
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not a media container")
    manifest = EpisodeAssemblyManifest(
        clips=[corrupt],
        output=tmp_path / "episode.mp4",
        width=320,
        height=240,
    )

    with pytest.raises(MediaAssemblyError, match="Command failed"):
        assemble_episode(manifest)

    # Input probing fails before rendering, so no intermediate workspace is needed.
    assert not list(tmp_path.glob(".episode.assembly-*"))
    assert not (tmp_path / "episode.mp4").exists()


def test_output_cannot_overwrite_source_clip(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    with pytest.raises(ValueError, match="must not overwrite"):
        EpisodeAssemblyManifest(clips=[source], output=source)



def test_manifest_cli_runs_one_media_job(tmp_path: Path) -> None:
    clip = tmp_path / "clip.mp4"
    output = tmp_path / "cli-episode.mp4"
    manifest_path = tmp_path / "manifest.json"
    _create_clip(clip, "green")
    manifest_path.write_text(
        json.dumps(
            {
                "clips": [str(clip)],
                "output": str(output),
                "width": 320,
                "height": 240,
                "frame_rate": 24,
            }
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.services.media_assembly",
            str(manifest_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["output"] == str(output.resolve())
    assert result["width"] == 320
    assert result["height"] == 240
    assert output.is_file()



def test_failed_output_validation_preserves_old_output_and_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clip = tmp_path / "clip.mp4"
    output = tmp_path / "episode.mp4"
    _create_clip(clip, "yellow")
    manifest = EpisodeAssemblyManifest(
        clips=[clip],
        output=output,
        width=320,
        height=240,
        frame_rate=24,
    )
    assemble_episode(manifest)
    previous_output = output.read_bytes()
    original_probe = media_assembly._probe

    def report_invalid_candidate(path: Path) -> dict[str, object]:
        metadata = original_probe(path)
        if path.name == "validated-candidate.mp4":
            metadata["format"]["duration"] = "999"
        return metadata

    monkeypatch.setattr(media_assembly, "_probe", report_invalid_candidate)

    with pytest.raises(MediaAssemblyError, match="duration mismatch"):
        assemble_episode(manifest)

    assert output.read_bytes() == previous_output
    assert list(tmp_path.glob(".episode.assembly-*"))
