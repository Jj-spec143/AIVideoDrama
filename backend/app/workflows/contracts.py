"""Serializable contracts for the M0.3 workflow proof."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EpisodeWork:
    episode_number: int
    workflow_id: str


@dataclass(frozen=True)
class ActivityCommand:
    workflow_id: str
    activity_key: str
    payload: dict[str, object]


@dataclass(frozen=True)
class ActivityResult:
    workflow_id: str
    activity_key: str
    result: dict[str, object]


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
