"""Health and readiness endpoints."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness check; dependency readiness checks will be added with infrastructure."""
    return {"status": "ok"}
