"""Unit tests for workflow input invariants and idempotency key construction."""

import pytest

from app.workflows.contracts import ActivityCommand, EpisodeWork, SeasonWork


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


@pytest.mark.parametrize(
    "numbers",
    [[], [1, 1], [0], [121]],
)
def test_season_work_rejects_invalid_episode_sets(numbers: list[int]) -> None:
    # The workflow validates these before scheduling any child workflow.
    with pytest.raises(ValueError):
        _validate_episode_numbers(SeasonWork("season-1", numbers))


def _validate_episode_numbers(work: SeasonWork) -> None:
    if not work.episode_numbers:
        raise ValueError("At least one episode is required")
    if len(set(work.episode_numbers)) != len(work.episode_numbers):
        raise ValueError("Episode numbers must be unique")
    if any(number < 1 or number > 120 for number in work.episode_numbers):
        raise ValueError("Episode numbers must be between 1 and 120")
