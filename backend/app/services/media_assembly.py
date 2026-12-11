"""Deterministic FFmpeg episode assembly spike.

Inputs are local, pre-approved media files. The assembler never fetches remote URLs.
Failed workspaces are intentionally retained for diagnosis; successful ones are removed
only after the rendered output passes ffprobe validation.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator


class MediaAssemblyError(RuntimeError):
    """Raised when an input, FFmpeg operation, or output validation fails."""


class EpisodeAssemblyManifest(BaseModel):
    """Ordered source clips and optional soundtrack for one MP4 episode."""

    clips: list[Path] = Field(min_length=1)
    output: Path
    audio: Path | None = None
    width: int = Field(default=1280, ge=16, le=7680)
    height: int = Field(default=720, ge=16, le=4320)
    frame_rate: int = Field(default=30, ge=1, le=120)
    validation_tolerance_seconds: float = Field(default=0.25, gt=0, le=5)

    @model_validator(mode="after")
    def output_must_not_be_an_input(self) -> EpisodeAssemblyManifest:
        output = self.output.resolve()
        inputs = [path.resolve() for path in self.clips]
        if self.audio is not None:
            inputs.append(self.audio.resolve())
        if output in inputs:
            raise ValueError("Output path must not overwrite a source media file")
        return self


@dataclass(frozen=True)
class MediaAssemblyResult:
    output: Path
    duration_seconds: float
    width: int
    height: int
    video_codec: str
    audio_codec: str


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise MediaAssemblyError(
            f"Required media executable is unavailable: {command[0]}"
        ) from exc
    if completed.returncode != 0:
        details = completed.stderr.strip()[-4000:]
        raise MediaAssemblyError(
            f"Command failed ({command[0]}, exit {completed.returncode}): {details}"
        )
    return completed


def _probe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise MediaAssemblyError(f"Media input does not exist or is not a file: {path}")
    completed = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
    )
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise MediaAssemblyError(f"ffprobe returned invalid metadata for {path}") from exc


def _duration(metadata: dict[str, Any], path: Path) -> float:
    try:
        value = float(metadata["format"]["duration"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MediaAssemblyError(f"Could not determine media duration: {path}") from exc
    if value <= 0:
        raise MediaAssemblyError(f"Media has no positive duration: {path}")
    return value


def _quote_concat_path(path: Path) -> str:
    # FFmpeg concat demuxer uses single-quoted paths with backslash escaping.
    escaped = str(path).replace("\\", "\\\\").replace("'", "'\\''")
    return f"file '{escaped}'"


def assemble_episode(manifest: EpisodeAssemblyManifest) -> MediaAssemblyResult:
    """Normalize, concatenate, mux, and validate an episode using FFmpeg."""

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise MediaAssemblyError("Both ffmpeg and ffprobe must be installed")

    for clip in manifest.clips:
        metadata = _probe(clip)
        has_video = any(
            stream.get("codec_type") == "video"
            for stream in metadata.get("streams", [])
        )
        if not has_video:
            raise MediaAssemblyError(f"Input contains no video stream: {clip}")

    if manifest.audio is not None:
        audio_metadata = _probe(manifest.audio)
        has_audio = any(
            stream.get("codec_type") == "audio"
            for stream in audio_metadata.get("streams", [])
        )
        if not has_audio:
            raise MediaAssemblyError(f"Audio input contains no audio stream: {manifest.audio}")

    output = manifest.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(
        tempfile.mkdtemp(prefix=f".{output.stem}.assembly-", dir=output.parent)
    )
    normalized: list[Path] = []

    try:
        for index, clip in enumerate(manifest.clips):
            normalized_clip = workspace / f"clip-{index:04d}.mp4"
            video_filter = (
                f"scale={manifest.width}:{manifest.height}:"
                "force_original_aspect_ratio=decrease,"
                f"pad={manifest.width}:{manifest.height}:(ow-iw)/2:(oh-ih)/2,"
                f"fps={manifest.frame_rate},format=yuv420p,setpts=PTS-STARTPTS"
            )
            _run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(clip),
                    "-vf",
                    video_filter,
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "23",
                    str(normalized_clip),
                ]
            )
            normalized.append(normalized_clip)

        concat_list = workspace / "concat.txt"
        concat_list.write_text(
            "\n".join(_quote_concat_path(path) for path in normalized) + "\n",
            encoding="utf-8",
        )
        expected_duration = sum(
            _duration(_probe(path), path) for path in normalized
        )

        mux_command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
        ]
        if manifest.audio is None:
            mux_command.extend(
                [
                    "-f",
                    "lavfi",
                    "-t",
                    str(expected_duration),
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=48000",
                ]
            )
        else:
            mux_command.extend(["-i", str(manifest.audio)])

        candidate = workspace / "validated-candidate.mp4"
        mux_command.extend(
            [
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-af",
                f"apad,atrim=duration={expected_duration:.6f}",
                "-t",
                f"{expected_duration:.6f}",
                "-movflags",
                "+faststart",
                str(candidate),
            ]
        )
        _run(mux_command)

        result_metadata = _probe(candidate)
        streams = result_metadata.get("streams", [])
        video = next(
            (stream for stream in streams if stream.get("codec_type") == "video"),
            None,
        )
        audio = next(
            (stream for stream in streams if stream.get("codec_type") == "audio"),
            None,
        )
        if video is None or audio is None:
            raise MediaAssemblyError("Rendered output must contain video and audio streams")

        actual_duration = _duration(result_metadata, candidate)
        if (
            abs(actual_duration - expected_duration)
            > manifest.validation_tolerance_seconds
        ):
            raise MediaAssemblyError(
                "Rendered duration mismatch: "
                f"expected {expected_duration:.3f}s, got {actual_duration:.3f}s"
            )

        width = int(video["width"])
        height = int(video["height"])
        if width != manifest.width or height != manifest.height:
            raise MediaAssemblyError(
                f"Rendered dimensions mismatch: expected "
                f"{manifest.width}x{manifest.height}, got {width}x{height}"
            )

        # Keep an existing valid output untouched until the new candidate passes QA.
        candidate.replace(output)
        result = MediaAssemblyResult(
            output=output,
            duration_seconds=actual_duration,
            width=width,
            height=height,
            video_codec=str(video.get("codec_name", "unknown")),
            audio_codec=str(audio.get("codec_name", "unknown")),
        )
    except Exception:
        # Retain the workspace on failure so operators can inspect intermediate files.
        raise
    else:
        shutil.rmtree(workspace)
        return result



def main(argv: list[str] | None = None) -> int:
    """Run one manifest as a short-lived media worker process."""
    parser = argparse.ArgumentParser(description="Assemble an episode using FFmpeg")
    parser.add_argument("manifest", type=Path, help="JSON episode assembly manifest")
    args = parser.parse_args(argv)

    try:
        manifest = EpisodeAssemblyManifest.model_validate_json(
            args.manifest.read_text(encoding="utf-8")
        )
        result = assemble_episode(manifest)
    except (OSError, ValidationError, MediaAssemblyError) as exc:
        print(f"Media assembly failed: {exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "output": str(result.output),
                "duration_seconds": result.duration_seconds,
                "width": result.width,
                "height": result.height,
                "video_codec": result.video_codec,
                "audio_codec": result.audio_codec,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
