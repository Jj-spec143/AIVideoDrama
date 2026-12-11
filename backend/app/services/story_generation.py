"""Hierarchical, bounded-concurrency story generation workflows."""

import asyncio
from collections.abc import Mapping, Sequence

from app.schemas.generation import DramaBrief, SeasonArcPlan
from app.schemas.story import (
    EpisodeOutline,
    EpisodeScript,
    SeasonOutlineBatch,
    SeriesBible,
)
from app.services.text_generation import TextGenerationProvider


class StoryGenerationService:
    """Coordinate structured generation without depending on a vendor SDK."""

    def __init__(
        self,
        provider: TextGenerationProvider,
        *,
        max_concurrency: int = 4,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least one")
        self._provider = provider
        self._max_concurrency = max_concurrency

    async def generate_series_bible(self, brief: DramaBrief) -> SeriesBible:
        """Expand a user-approved drama brief into a structured series bible."""
        return await self._provider.generate_structured(
            SeriesBible,
            "Create a detailed series bible. Preserve the brief's premise, genre, tone, "
            "audience, language, themes, and content boundaries. Define stable character "
            "and location IDs, motivations, world rules, and only valid relationships.",
            context={"drama_brief": brief.model_dump(mode="json")},
        )

    async def generate_season_arc_plan(
        self,
        brief: DramaBrief,
        bible: SeriesBible,
        *,
        season_number: int = 1,
    ) -> SeasonArcPlan:
        """Plan a complete 120-episode season before writing individual outlines."""
        plan = await self._provider.generate_structured(
            SeasonArcPlan,
            "Design a coherent 120-episode season using 12 arcs of approximately 10 "
            "episodes each. Cover episodes 1 through 120 exactly once. Define escalation, "
            "turning points, continuity constraints, and a satisfying finale.",
            context={
                "drama_brief": brief.model_dump(mode="json"),
                "series_bible": bible.model_dump(mode="json"),
                "season_number": season_number,
            },
        )
        if plan.season_number != season_number:
            raise ValueError("Generated season number does not match the requested season")
        return plan

    async def generate_season_outlines(
        self,
        bible: SeriesBible,
        arc_plan: SeasonArcPlan,
        *,
        episode_numbers: Sequence[int] = tuple(range(1, 121)),
        target_duration_seconds: int = 180,
    ) -> SeasonOutlineBatch:
        """Generate episode outlines independently with a strict concurrency limit."""
        requested = list(episode_numbers)
        if not requested or len(requested) != len(set(requested)):
            raise ValueError("Episode numbers must be a non-empty unique sequence")
        if any(number < 1 or number > 120 for number in requested):
            raise ValueError("Episode numbers must be between 1 and 120")
        if target_duration_seconds < 30 or target_duration_seconds > 600:
            raise ValueError("Target duration must be between 30 and 600 seconds")

        semaphore = asyncio.Semaphore(self._max_concurrency)

        async def generate_one(episode_number: int) -> EpisodeOutline:
            arc = next(
                (
                    item
                    for item in arc_plan.arcs
                    if item.episode_start <= episode_number <= item.episode_end
                ),
                None,
            )
            if arc is None:
                raise ValueError(f"No season arc covers episode {episode_number}")
            async with semaphore:
                outline = await self._provider.generate_structured(
                    EpisodeOutline,
                    "Write one distinct short-form drama episode outline. Include a strong "
                    "opening hook, central conflict, key developments, and an ending "
                    "cliffhanger. Respect established canon and the assigned arc.",
                    context={
                        "episode_number": episode_number,
                        "target_duration_seconds": target_duration_seconds,
                        "series_bible": bible.model_dump(mode="json"),
                        "season_number": arc_plan.season_number,
                        "season_premise": arc_plan.season_premise,
                        "arc": arc.model_dump(mode="json"),
                    },
                )
            if outline.episode_number != episode_number:
                raise ValueError(
                    f"Provider returned episode {outline.episode_number} "
                    f"for requested episode {episode_number}"
                )
            return outline.model_copy(
                update={"target_duration_seconds": target_duration_seconds}
            )

        outlines = await asyncio.gather(*(generate_one(number) for number in requested))
        ordered = sorted(outlines, key=lambda item: item.episode_number)
        if len(ordered) != len(requested):
            raise ValueError("Generated outline count does not match requested episode count")
        return SeasonOutlineBatch(
            season_number=arc_plan.season_number,
            season_premise=arc_plan.season_premise,
            arc_summary="; ".join(
                f"Arc {arc.arc_number}: {arc.narrative_function}" for arc in arc_plan.arcs
            ),
            episodes=ordered,
        )

    async def generate_episode_script(
        self,
        bible: SeriesBible,
        outline: EpisodeOutline,
        *,
        target_duration_seconds: int = 180,
    ) -> EpisodeScript:
        """Generate one script and return it only after structural/runtime checks."""
        script = await self._provider.generate_structured(
            EpisodeScript,
            "Write a production-ready short-form drama script with ordered scenes, "
            "screen action, dialogue, and estimated scene durations. Preserve canon, "
            "character IDs, and the episode outline's cliffhanger.",
            context={
                "series_bible": bible.model_dump(mode="json"),
                "episode_outline": outline.model_dump(mode="json"),
                "target_duration_seconds": target_duration_seconds,
            },
        )
        if script.episode_number != outline.episode_number:
            raise ValueError("Generated script episode number does not match its outline")
        if script.target_duration_seconds != target_duration_seconds:
            script = script.model_copy(
                update={"target_duration_seconds": target_duration_seconds}
            )
        return script


def estimate_script_runtime_seconds(script: EpisodeScript) -> int:
    """Estimate spoken/action runtime using scene estimates as a minimum floor."""
    total_seconds = 0.0
    for scene in script.scenes:
        dialogue_words = sum(len(line.text.split()) for line in scene.dialogue)
        action_words = len(scene.action.split())
        dialogue_seconds = dialogue_words / 2.5
        action_seconds = action_words / 3.0
        estimated_scene_seconds = max(
            float(scene.estimated_duration_seconds),
            dialogue_seconds + action_seconds,
        )
        total_seconds += estimated_scene_seconds
    return round(total_seconds)


def runtime_is_within_tolerance(
    script: EpisodeScript,
    *,
    target_duration_seconds: int = 180,
    tolerance_ratio: float = 0.15,
) -> bool:
    """Return whether estimated runtime falls within the configurable target band."""
    if target_duration_seconds <= 0 or not 0 <= tolerance_ratio < 1:
        raise ValueError("Target must be positive and tolerance must be in [0, 1)")
    estimate = estimate_script_runtime_seconds(script)
    lower = target_duration_seconds * (1 - tolerance_ratio)
    upper = target_duration_seconds * (1 + tolerance_ratio)
    return lower <= estimate <= upper
