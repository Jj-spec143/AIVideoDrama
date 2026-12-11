"""Shared Temporal client dependency for API workflow commands."""

import asyncio

from temporalio.client import Client

from app.core.config import settings

_temporal_client: Client | None = None
_temporal_client_lock = asyncio.Lock()


async def get_temporal_client() -> Client:
    """Return a process-scoped Temporal client connection."""
    global _temporal_client
    if _temporal_client is None:
        async with _temporal_client_lock:
            if _temporal_client is None:
                _temporal_client = await Client.connect(settings.temporal_address)
    return _temporal_client
