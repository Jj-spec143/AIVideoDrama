"""Serializable contracts for the M0.3 workflow proof."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EpisodeWork:
    episode_number: int
    workflow_id: str


@dataclass(frozen=True)
class ActivityCommand:
    workflow_id: str
    activity_key: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class ActivityResult:
    workflow_id: str
    activity_key: str
    result: dict[str, Any]


@dataclass(frozen=True)
class SeasonWork:
    workflow_id: str
    episode_numbers: list[int]


@dataclass(frozen=True)
class SeasonProgress:
    workflow_id: str
    total: int
    completed: list[int]
    failed: list[int]

def validate_episode_numbers(numbers: list[int]) -> None:
    """Reject invalid season episode selections before scheduling child workflows."""
    if not numbers:
        raise ValueError("At least one episode is required")
    if len(set(numbers)) != len(numbers):
        raise ValueError("Episode numbers must be unique")
    if any(number < 1 or number > 120 for number in numbers):
        raise ValueError("Episode numbers must be between 1 and 120")



@dataclass(frozen=True)
class MediaAssemblyCommand:
    """Serializable request for one FFmpeg assembly activity."""

    clips: list[str]
    audio_path: str
    output_path: str
    width: int = 1280
    height: int = 720
    frame_rate: int = 24
    expected_duration_seconds: float | None = None
    duration_tolerance_seconds: float = 0.75


@dataclass(frozen=True)
class MediaAssemblyResult:
    """Serializable metadata returned after output validation."""

    output_path: str
    duration_seconds: float
    width: int
    height: int
    video_codec: str
    audio_codec: str
