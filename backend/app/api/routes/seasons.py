"""Owner-scoped season and episode endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.db.session import get_session
from app.models.episode import Episode
from app.models.project import Project
from app.models.season import Season
from app.models.user import User
from app.schemas.episode import EpisodeCreate, EpisodeRead, EpisodeUpdate
from app.schemas.season import SeasonCreate, SeasonRead, SeasonUpdate

router = APIRouter(tags=["seasons and episodes"])


async def _owned_project(
    project_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == user_id,
        )
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


async def _owned_season(
    season_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Season:
    season = await session.scalar(
        select(Season)
        .join(Project, Season.project_id == Project.id)
        .where(
            Season.id == season_id,
            Project.owner_id == user_id,
        )
    )
    if season is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Season not found")
    return season


async def _owned_episode(
    episode_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Episode:
    episode = await session.scalar(
        select(Episode)
        .join(Season, Episode.season_id == Season.id)
        .join(Project, Season.project_id == Project.id)
        .where(
            Episode.id == episode_id,
            Project.owner_id == user_id,
        )
    )
    if episode is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Episode not found")
    return episode


@router.post(
    "/projects/{project_id}/seasons",
    response_model=SeasonRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_season(
    project_id: UUID,
    payload: SeasonCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Season:
    await _owned_project(project_id, current_user.id, session)
    season = Season(project_id=project_id, **payload.model_dump())
    session.add(season)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Season number already exists in this project",
        ) from None
    await session.refresh(season)
    return season


@router.get("/projects/{project_id}/seasons", response_model=list[SeasonRead])
async def list_seasons(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Season]:
    await _owned_project(project_id, current_user.id, session)
    result = await session.scalars(
        select(Season)
        .where(Season.project_id == project_id)
        .order_by(Season.season_number)
    )
    return list(result.all())


@router.get("/seasons/{season_id}", response_model=SeasonRead)
async def get_season(
    season_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Season:
    return await _owned_season(season_id, current_user.id, session)


@router.patch("/seasons/{season_id}", response_model=SeasonRead)
async def update_season(
    season_id: UUID,
    payload: SeasonUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Season:
    season = await _owned_season(season_id, current_user.id, session)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(season, field, value)
    await session.commit()
    await session.refresh(season)
    return season


@router.post(
    "/seasons/{season_id}/episodes",
    response_model=EpisodeRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_episode(
    season_id: UUID,
    payload: EpisodeCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Episode:
    await _owned_season(season_id, current_user.id, session)
    episode = Episode(season_id=season_id, **payload.model_dump())
    session.add(episode)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Episode number already exists in this season",
        ) from None
    await session.refresh(episode)
    return episode


@router.get("/seasons/{season_id}/episodes", response_model=list[EpisodeRead])
async def list_episodes(
    season_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Episode]:
    await _owned_season(season_id, current_user.id, session)
    result = await session.scalars(
        select(Episode)
        .where(Episode.season_id == season_id)
        .order_by(Episode.episode_number)
    )
    return list(result.all())


@router.get("/episodes/{episode_id}", response_model=EpisodeRead)
async def get_episode(
    episode_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Episode:
    return await _owned_episode(episode_id, current_user.id, session)


@router.patch("/episodes/{episode_id}", response_model=EpisodeRead)
async def update_episode(
    episode_id: UUID,
    payload: EpisodeUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Episode:
    episode = await _owned_episode(episode_id, current_user.id, session)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(episode, field, value)
    await session.commit()
    await session.refresh(episode)
    return episode
