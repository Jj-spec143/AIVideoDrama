"""FastAPI application entrypoint."""

from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.projects import router as projects_router
from app.api.routes.project_sync import router as project_sync_router
from app.api.routes.seasons import router as seasons_router
from app.api.routes.story_documents import router as story_documents_router
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
    description="Backend API for the AI Video Drama platform.",
)

app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(projects_router, prefix=settings.api_v1_prefix)
app.include_router(project_sync_router, prefix=settings.api_v1_prefix)
app.include_router(seasons_router, prefix=settings.api_v1_prefix)
app.include_router(story_documents_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    """Return basic service metadata."""
    return {"service": settings.app_name, "status": "ok"}
