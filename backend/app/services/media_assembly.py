"""Deterministic FFmpeg episode assembly with post-render validation."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EpisodeAssemblyManifest:
    """Inputs and output requirements for one assembled episode."""

    clips: tuple[Path, ...]
    audio: Path
    output: Path
    width: int = 1280
    height: int = 720
    frame_rate: int = 24
    expected_duration_seconds: float | None = None
    duration_tolerance_seconds: float = 0.75


@dataclass(frozen=True)
class AssemblyResult:
    """Validated metadata for a completed episode render."""

    output_path: Path
    duration_seconds: float
    width: int
    height: int
    video_codec: str
    audio_codec: str


class AssemblyError(RuntimeError):
    """Raised when FFmpeg assembly or output validation fails."""

    def __init__(self, message: str, diagnostics_directory: Path) -> None:
        super().__init__(message)
        self.diagnostics_directory = diagnostics_directory


class FFmpegAssembler:
    """Assemble ordered video clips with a supplied audio track."""

    def __init__(
        self,
        ffmpeg_binary: str = "ffmpeg",
        ffprobe_binary: str = "ffprobe",
        timeout_seconds: int = 900,
    ) -> None:
        self.ffmpeg_binary = ffmpeg_binary
        self.ffprobe_binary = ffprobe_binary
        self.timeout_seconds = timeout_seconds

    def assemble(self, manifest: EpisodeAssemblyManifest) -> AssemblyResult:
        """Render to a staging directory, validate, then atomically publish output."""
        self._validate_manifest(manifest)
        ffmpeg = shutil.which(self.ffmpeg_binary)
        ffprobe = shutil.which(self.ffprobe_binary)
        if ffmpeg is None or ffprobe is None:
            missing = "ffmpeg" if ffmpeg is None else "ffprobe"
            raise FileNotFoundError(f"Required media tool '{missing}' was not found on PATH")

        output = manifest.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        work_directory = Path(
            tempfile.mkdtemp(prefix=".aivideodrama-assembly-", dir=output.parent)
        )
        staged_output = work_directory / "episode.mp4"

        try:
            command = self._build_command(ffmpeg, manifest, staged_output)
            self._run(command, "FFmpeg render")
            probe = self._probe(ffprobe, staged_output)
            result = self._validate_output(manifest, output, probe)
            os.replace(staged_output, output)
            shutil.rmtree(work_directory)
            return result
        except Exception as exc:
            if isinstance(exc, AssemblyError):
                raise
            detail = str(exc)
            if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
                detail = exc.stderr[-3000:]
            try:
                (work_directory / "failure.log").write_text(detail, encoding="utf-8")
            except OSError:
                pass
            raise AssemblyError(
                f"Episode assembly failed: {detail}. Diagnostics retained at "
                f"{work_directory}",
                diagnostics_directory=work_directory,
            ) from exc

    @staticmethod
    def _validate_manifest(manifest: EpisodeAssemblyManifest) -> None:
        if not manifest.clips:
            raise ValueError("At least one video clip is required")
        if manifest.width <= 0 or manifest.height <= 0 or manifest.frame_rate <= 0:
            raise ValueError("Output dimensions and frame rate must be positive")
        if manifest.duration_tolerance_seconds < 0:
            raise ValueError("Duration tolerance cannot be negative")
        if (
            manifest.expected_duration_seconds is not None
            and manifest.expected_duration_seconds <= 0
        ):
            raise ValueError("Expected duration must be positive")
        inputs = (*manifest.clips, manifest.audio)
        for path in inputs:
            if not path.is_file():
                raise FileNotFoundError(f"Media input does not exist or is not a file: {path}")
        output = manifest.output.expanduser().resolve()
        if output in {path.expanduser().resolve() for path in inputs}:
            raise ValueError("Output path must not overwrite an input media file")

    def _build_command(
        self,
        ffmpeg: str,
        manifest: EpisodeAssemblyManifest,
        staged_output: Path,
    ) -> list[str]:
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
        for clip in manifest.clips:
            command.extend(["-i", str(clip)])
        command.extend(["-i", str(manifest.audio)])

        filters: list[str] = []
        labels: list[str] = []
        for index in range(len(manifest.clips)):
            label = f"video{index}"
            filters.append(
                f"[{index}:v:0]setpts=PTS-STARTPTS,"
                f"scale={manifest.width}:{manifest.height}:"
                "force_original_aspect_ratio=decrease,"
                f"pad={manifest.width}:{manifest.height}:(ow-iw)/2:(oh-ih)/2,"
                f"fps={manifest.frame_rate},setsar=1,format=yuv420p[{label}]"
            )
            labels.append(f"[{label}]")
        filters.append(
            f"{''.join(labels)}concat=n={len(manifest.clips)}:v=1:a=0[videoout]"
        )
        audio_index = len(manifest.clips)
        command.extend(
            [
                "-filter_complex",
                ";".join(filters),
                "-map",
                "[videoout]",
                "-map",
                f"{audio_index}:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(staged_output),
            ]
        )
        return command

    def _run(self, command: list[str], operation: str) -> str:
        completed = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
        )
        return completed.stdout

    def _probe(self, ffprobe: str, output: Path) -> dict[str, Any]:
        completed = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height",
                "-of",
                "json",
                str(output),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=min(self.timeout_seconds, 60),
        )
        return json.loads(completed.stdout)

    @staticmethod
    def _validate_output(
        manifest: EpisodeAssemblyManifest,
        output: Path,
        probe: dict[str, Any],
    ) -> AssemblyResult:
        streams = probe.get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
        if video is None or audio is None:
            raise ValueError("Rendered output must contain both video and audio streams")

        duration = float(probe.get("format", {}).get("duration", 0))
        if duration <= 0:
            raise ValueError("Rendered output has an invalid duration")
        if manifest.expected_duration_seconds is not None:
            difference = abs(duration - manifest.expected_duration_seconds)
            if difference > manifest.duration_tolerance_seconds:
                raise ValueError(
                    f"Rendered duration {duration:.3f}s differs from expected "
                    f"{manifest.expected_duration_seconds:.3f}s by {difference:.3f}s "
                    f"(tolerance {manifest.duration_tolerance_seconds:.3f}s)"
                )

        width = int(video.get("width", 0))
        height = int(video.get("height", 0))
        if width != manifest.width or height != manifest.height:
            raise ValueError(
                f"Rendered dimensions {width}x{height} do not match requested "
                f"{manifest.width}x{manifest.height}"
            )
        return AssemblyResult(
            output_path=output,
            duration_seconds=duration,
            width=width,
            height=height,
            video_codec=str(video.get("codec_name", "unknown")),
            audio_codec=str(audio.get("codec_name", "unknown")),
        )
