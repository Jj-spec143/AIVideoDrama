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
class SeriesBibleGenerationCommand:
    """Owner-scoped request to generate and persist one series bible version."""

    project_id: str
    owner_user_id: str
    version: int
    brief: dict[str, Any]


@dataclass(frozen=True)
class PersistSeriesBibleCommand:
    """Validated series bible payload awaiting immutable persistence."""

    project_id: str
    owner_user_id: str
    version: int
    payload: dict[str, Any]


@dataclass(frozen=True)
class PersistedStoryDocument:
    document_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class SeriesBibleGenerationResult:
    workflow_id: str
    document_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class StoryGenerationProgress:
    workflow_id: str
    status: str
    document_id: str | None = None
