"""Unit tests for workflow input invariants and idempotency key construction."""

import pytest

from app.workflows.contracts import (
    ActivityCommand,
    EpisodeWork,
    SeasonWork,
    validate_episode_numbers,
)


def test_episode_activity_key_is_stable() -> None:
    work = EpisodeWork(episode_number=12, workflow_id="season-1")
    first = ActivityCommand(
        workflow_id=work.workflow_id,
        activity_key=f"episode:{work.episode_number}:outline",
        payload={"episode_number": work.episode_number},
    )
    second = ActivityCommand(
        workflow_id=work.workflow_id,
        activity_key=f"episode:{work.episode_number}:outline",
        payload={"episode_number": work.episode_number},
    )
    assert first == second


@pytest.mark.parametrize("numbers", [[], [1, 1], [0], [121]])
def test_season_work_rejects_invalid_episode_sets(numbers: list[int]) -> None:
    with pytest.raises(ValueError):
        validate_episode_numbers(numbers)


def test_season_work_accepts_valid_episode_selection() -> None:
    work = SeasonWork("season-1", [1, 4, 120])
    validate_episode_numbers(work.episode_numbers)
